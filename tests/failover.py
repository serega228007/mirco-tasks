"""Испытания только на локальном учебном стенде. На время теста остановить работу через браузер."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from api import check, cleanup, login, path, root, user

os.chdir(root)
state = Path("/var/lib/tasks-exam")


def run(*cmd):
    return subprocess.check_output(cmd, text=True, timeout=90).strip()


def sql(container, query, db="tasks"):
    return run("podman", "exec", container, "psql", "-U", "postgres", "-d", db,
               "-v", "ON_ERROR_STOP=1", "-Atc", query)


def firewall():
    rule = ("insert rule inet tasks services ip saddr 10.77.3.11-10.77.3.12 "
            "ip daddr { 10.77.3.2, 10.77.3.7 } tcp dport 5432 counter reject")
    try:
        run("nft", rule)
        check("POST", path, 503, {"title": login})
        print(run("nft", "list", "chain", "inet", "tasks", "services").splitlines()[2])
    finally:
        run("nft", "-f", "infra/firewall.nft")
    task = check("POST", path, 201, {"title": login})
    check("DELETE", f"{path}/{task['id']}", 204)


def leader(node):
    members = json.loads(run("podman", "exec", node, "rabbitmq-queues", "quorum_status",
                             "complete", "--formatter", "json"))
    return next(row["Node Name"].split("@")[1] for row in members if row["Raft State"] == "leader")


def broker():
    first = leader("tasks-mq1")
    other = "tasks-mq2" if first == "tasks-mq1" else "tasks-mq1"
    tasks = [check("POST", path, 201, {"title": login}) for _ in range(2)]
    run("podman", "stop", "-t", "5", "tasks-worker")
    try:
        check("POST", f"{path}/{tasks[0]['id']}/complete", 202)
        assert not sql("tasks-db", f"SELECT id FROM tasks WHERE id={tasks[0]['id']} AND done")
        started = time.monotonic()
        run("podman", "kill", "--signal", "KILL", first)
        time.sleep(3)
        new = leader(other)
        print(f"Лидер {first} -> {new}, подтверждено через {time.monotonic()-started:.2f} с")
        assert new != first
        check("POST", f"{path}/{tasks[1]['id']}/complete", 202)
        run("podman", "start", "tasks-worker")
        for _ in range(30):
            rows = check("GET", path, 200)
            if sum(t["title"] == login and t["done"] for t in rows) == 2:
                break
            time.sleep(1)
        else:
            raise AssertionError("Не получены обе команды")
        print("Обработаны команды до и после аварии")
    finally:
        run("podman", "start", first, "tasks-worker")
        for task in tasks:
            check("DELETE", f"{path}/{task['id']}", 204)


def backup():
    dump = state / f"{login}.dump"
    with dump.open("wb") as file:
        subprocess.run(["podman", "exec", "tasks-db", "pg_dump", "-U", "postgres",
                        "-Fc", "tasks"], stdout=file, check=True)
    run("podman", "exec", "tasks-db", "createdb", "-U", "postgres", login)
    try:
        with dump.open("rb") as file:
            subprocess.run(["podman", "exec", "-i", "tasks-db", "pg_restore", "-U", "postgres",
                            "--exit-on-error", "-d", login], stdin=file, check=True)
        for table, key in [("tasks", "id"), ("users", "login")]:
            query = f"SELECT * FROM {table} ORDER BY {key}"
            assert sql("tasks-db", query) == sql("tasks-db", query, login)
        print(f"Копия {dump}, {dump.stat().st_size} байт. Обе таблицы совпали.")
    finally:
        run("podman", "exec", "tasks-db", "dropdb", "-U", "postgres", login)


def database():
    task = check("POST", path, 201, {"title": login})
    backup()
    assert sql("tasks-standby", "SELECT pg_is_in_recovery()") == "t"
    assert sql("tasks-standby", f"SELECT title FROM tasks WHERE id={task['id']}") == login
    standby = run("podman", "inspect", "tasks-standby", "--format",
                  '{{range .Mounts}}{{if eq .Destination "/var/lib/postgresql/data"}}{{.Name}}{{end}}{{end}}')
    assert standby.startswith("tasks-standby")
    started = time.monotonic()
    run("podman", "kill", "--signal", "KILL", "tasks-db")
    assert run("podman", "inspect", "-f", "{{.State.Running}}", "tasks-db") == "false"
    run("podman", "exec", "-u", "postgres", "tasks-standby", "pg_ctl", "promote", "-w")
    # При следующем up повышенный том станет основным, прежний останется в архиве.
    (state / "primary").write_text(standby)
    assert sql("tasks-standby", "SELECT pg_is_in_recovery()") == "f"
    assert task in check("GET", path, 200)
    new = check("POST", path, 201, {"title": login})
    print(f"Новая запись через API через {time.monotonic()-started:.2f} с. Том {standby}")
    for t in (task, new):
        check("DELETE", f"{path}/{t['id']}", 204)
    print("Для создания новой реплики выполните sudo bash run.sh up")


if __name__ == "__main__":
    tests = {"firewall": firewall, "broker": broker, "database": database}
    if len(sys.argv) != 2 or sys.argv[1] not in tests:
        sys.exit("Укажите firewall, broker или database")
    if sys.argv[1] == "database":
        rows = sql("tasks-db", "SELECT (SELECT count(*) FROM users) + (SELECT count(*) FROM tasks)")
        if rows != "0":
            sys.exit("Проверка переключения БД рассчитана на пустой учебный стенд.")
    user("editor")
    try:
        tests[sys.argv[1]]()
    finally:
        if run("podman", "inspect", "-f", "{{.State.Running}}", "tasks-db") == "true":
            cleanup(f"DELETE FROM users WHERE login = '{login}'")
        else:
            sql("tasks-standby", f"DELETE FROM users WHERE login = '{login}'")
