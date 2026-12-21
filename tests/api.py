"""Проверка API через внутренний HAProxy. Запуск из WSL от root."""
import base64
import json
import secrets
import subprocess
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

root = Path(__file__).resolve().parents[1]
password = secrets.token_hex(16)
login = "test_" + secrets.token_hex(5)


def user(role):
    subprocess.run(["bash", "run.sh", "user", login, role], cwd=root,
                   input=password + "\n", text=True, check=True)


def check(method, path, status, body=None, auth=True):
    headers = {"Content-Type": "application/json"}
    if auth:
        encoded = base64.b64encode(f"{login}:{password}".encode()).decode()
        headers["Authorization"] = "Basic " + encoded
    data = json.dumps(body).encode() if body is not None else None
    request = Request("http://10.77.1.3:8080" + path, data, headers, method=method)
    try:
        response = urlopen(request, timeout=15)
    except HTTPError as error:
        response = error
    with response:
        payload = response.read()
        assert response.status == status, (method, path, response.status, payload[:200])
        print(method, path, status)
        if response.headers.get_content_type() == "application/json":
            return json.loads(payload)
        return payload


def cleanup(sql):
    subprocess.run(["podman", "exec", "tasks-db", "psql", "-U", "postgres",
                    "-d", "tasks", "-v", "ON_ERROR_STOP=1", "-c", sql], check=True)


path = "/api/tasks"
if __name__ == "__main__":
    task_id = None
    try:
        assert check("GET", "/hello", 200) == b"hello-world"
        check("GET", path, 401, auth=False)
        check("GET", path, 401)
        user("reader")
        check("GET", path, 200)
        check("POST", path, 403, {"title": "Недостаточно прав"})
        user("editor")
        for title in ("  ", "я" * 121, None):
            check("POST", path, 400, {"title": title})
        task = check("POST", path, 201, {"title": " Разобрать O'Reilly "})
        task_id = int(task["id"])
        assert task["title"] == "Разобрать O'Reilly" and task["done"] is False
        item = f"{path}/{task_id}"
        assert task in check("GET", path, 200)
        assert task in check("GET", path, 200)
        check("POST", item + "/complete", 202)
        task["done"] = True
        for _ in range(10):
            if task in check("GET", path, 200):
                break
            time.sleep(1)
        else:
            raise AssertionError("Обработчик не завершил задачу")
        check("DELETE", item, 204)
        assert all(t["id"] != task_id for t in check("GET", path, 200))
        check("DELETE", item, 404)
        check("POST", item + "/complete", 404)
        task_id = None
    finally:
        if task_id is not None:
            cleanup(f"DELETE FROM tasks WHERE id = {task_id}")
        cleanup(f"DELETE FROM users WHERE login = '{login}'")
