"""Bikin database miawcare, isi tabel + data contoh, lalu simpan config.json."""
import getpass
import json
import os
import secrets
import sys

import psycopg2

BASE = os.path.dirname(os.path.abspath(__file__))
DB_NAME = "miawcare"


def ask(label, default):
    return input(f"{label} [{default}]: ").strip() or default


print("=== Setup database MiawCare ===")
print("Tekan Enter untuk pakai nilai di dalam [ ].\n")
conn_info = {
    "host": ask("Host", "localhost"),
    "port": int(ask("Port", "5432")),
    "user": ask("User PostgreSQL", "postgres"),
    "password": getpass.getpass("Password PostgreSQL / pgAdmin (tidak kelihatan saat diketik): "),
}

try:
    conn = psycopg2.connect(dbname="postgres", **conn_info)
except (psycopg2.OperationalError, UnicodeDecodeError) as e:
    sys.exit(f"\nGagal konek ke PostgreSQL. Cek password dan pastikan PostgreSQL menyala.\n{e}")

conn.autocommit = True
with conn.cursor() as cur:
    cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (DB_NAME,))
    exists = cur.fetchone()
    if exists:
        if ask(f"\nDatabase '{DB_NAME}' sudah ada. Reset semua datanya? (y/n)", "n").lower() != "y":
            print("Data lama dipertahankan.")
            reset = False
        else:
            reset = True
    else:
        cur.execute(f"CREATE DATABASE {DB_NAME} ENCODING 'UTF8' TEMPLATE template0")
        reset = True
conn.close()

if reset:
    with open(os.path.join(BASE, "database", "miawcare.sql"), encoding="utf-8") as f:
        script = f.read()
    conn = psycopg2.connect(dbname=DB_NAME, **conn_info)
    conn.set_client_encoding("UTF8")
    with conn, conn.cursor() as cur:
        cur.execute(script)
    conn.close()

with open(os.path.join(BASE, "config.json"), "w", encoding="utf-8") as f:
    json.dump({"db": {"dbname": DB_NAME, **conn_info}, "secret_key": secrets.token_hex(32)}, f, indent=2)
print("\nBeres! Database siap dipakai.")
