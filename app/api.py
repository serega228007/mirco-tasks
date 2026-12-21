import json
import logging
from contextlib import closing

import pika
import psycopg
from flask import Flask, Response, g, request
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest
from psycopg.rows import dict_row
from redis import RedisError, WatchError
from werkzeug.security import check_password_hash

from common import cache, invalidate_tasks, open_queue

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 4096
requests = Counter("tasks_http_requests", "HTTP responses by status", ["status"])
hits = Counter("tasks_cache_hits", "Lists served from Redis")


@app.get("/hello")
def hello():
    return "hello-world"


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), content_type=CONTENT_TYPE_LATEST)


@app.before_request
def authorize():
    if not request.path.startswith("/api/"):
        return
    auth = request.authorization
    if not auth or auth.type != "basic" or not auth.username or not auth.password:
        return {"error": "Укажите логин и пароль"}, 401
    if "\x00" in auth.username or len(auth.username) > 32 or len(auth.password) > 128:
        return {"error": "Неверный логин или пароль"}, 401

    g.db = psycopg.connect(autocommit=True, row_factory=dict_row)
    user = g.db.execute(
        "SELECT password_hash, role FROM users WHERE login = %s", (auth.username,)
    ).fetchone()
    if not user or not check_password_hash(user["password_hash"], auth.password):
        return {"error": "Неверный логин или пароль"}, 401
    if request.method not in ("GET", "HEAD") and user["role"] != "editor":
        return {"error": "Нужна роль редактора"}, 403
    if request.headers.get("Sec-Fetch-Site") in ("cross-site", "same-site"):
        return {"error": "Запрос с другого сайта"}, 403
    g.role = user["role"]


@app.teardown_request
def close_database(error):
    if "db" in g:
        g.db.close()


@app.after_request
def count_requests(response):
    if "role" in g:
        response.headers["X-Role"] = g.role
    if request.path != "/metrics":
        requests.labels(response.status_code).inc()
    return response


@app.errorhandler(psycopg.Error)
@app.errorhandler(pika.exceptions.AMQPError)
def unavailable(error):
    logging.error("Зависимость недоступна: %s", type(error).__name__)
    return {"error": "Сервис временно недоступен"}, 503


@app.get("/api/tasks")
def list_tasks():
    sql = "SELECT id, title, done FROM tasks ORDER BY id"
    try:
        # Если при чтении из БД список изменился, WATCH отменит запись устаревшего кэша.
        with cache.pipeline() as pipe:
            pipe.watch("tasks")
            saved = pipe.get("tasks")
            if saved:
                hits.inc()
                return json.loads(saved)
            tasks = g.db.execute(sql).fetchall()
            pipe.multi()
            pipe.set("tasks", json.dumps(tasks), ex=15)
            pipe.execute()
            return tasks
    except WatchError:
        return g.db.execute(sql).fetchall()
    except RedisError:
        logging.warning("Redis недоступен, чтение из PostgreSQL")
        return g.db.execute(sql).fetchall()


@app.post("/api/tasks")
def create_task():
    body = request.get_json(silent=True)
    title = body.get("title") if isinstance(body, dict) else None
    if not isinstance(title, str) or not 1 <= len(title.strip()) <= 120 or "\x00" in title:
        return {"error": "Введите от 1 до 120 символов"}, 400
    task = g.db.execute(
        "INSERT INTO tasks (title) VALUES (%s) RETURNING id, title, done", (title.strip(),)
    ).fetchone()
    invalidate_tasks()
    return task, 201


@app.post("/api/tasks/<int:task_id>/complete")
def complete_task(task_id):
    if not g.db.execute("SELECT id FROM tasks WHERE id = %s", (task_id,)).fetchone():
        return {"error": "Задача не найдена"}, 404
    connection, channel = open_queue()
    with closing(connection):
        channel.confirm_delivery()
        channel.basic_publish(
            exchange="", routing_key="complete", body=str(task_id).encode(),
            properties=pika.BasicProperties(delivery_mode=2), mandatory=True,
        )
    return {"id": task_id}, 202


@app.delete("/api/tasks/<int:task_id>")
def delete_task(task_id):
    deleted = g.db.execute("DELETE FROM tasks WHERE id = %s", (task_id,))
    if not deleted.rowcount:
        return {"error": "Задача не найдена"}, 404
    invalidate_tasks()
    return "", 204
