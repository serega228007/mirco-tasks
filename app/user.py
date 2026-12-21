import argparse
from getpass import getpass
import re
import sys

import psycopg
from werkzeug.security import generate_password_hash

parser = argparse.ArgumentParser(description="Создать пользователя или обновить пароль и роль")
parser.add_argument("login")
parser.add_argument("role", choices=["reader", "editor"])
args = parser.parse_args()
if not re.fullmatch(r"[a-zA-Z0-9_-]{1,32}", args.login):
    parser.error("Логин должен содержать 1–32 латинские буквы, цифры, _ или -")

password = getpass("Пароль (от 12 символов): ") if sys.stdin.isatty() else input()
if not 12 <= len(password) <= 128:
    parser.error("Допустимая длина пароля от 12 до 128 символов")

password_hash = generate_password_hash(password, method="scrypt:32768:8:3")
with psycopg.connect() as db:
    db.execute(
        """INSERT INTO users (login, password_hash, role) VALUES (%s, %s, %s)
           ON CONFLICT (login) DO UPDATE
           SET password_hash = EXCLUDED.password_hash, role = EXCLUDED.role""",
        (args.login, password_hash, args.role),
    )
print(f"{args.login} — {args.role}")
