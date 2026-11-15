import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

DAY = 86_400
DEFAULT_RETENTION = 30
DATABASE = Path(os.getenv("SKILLORBIT_WORKSPACE_DB") or Path(__file__).resolve().parent / "instance" / "workspaces.sqlite")


@contextmanager
def database():
    connection = sqlite3.connect(DATABASE, timeout=10)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA secure_delete = ON")
        with connection:
            yield connection
    finally:
        connection.close()


def initialize():
    DATABASE.parent.mkdir(parents=True, exist_ok=True)
    with database() as connection:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute(
            "CREATE TABLE IF NOT EXISTS candidate_workspaces "
            "(workspace_key TEXT PRIMARY KEY, filename TEXT NOT NULL, candidates TEXT NOT NULL, "
            "uploaded_at INTEGER NOT NULL, expires_at INTEGER NOT NULL)"
        )
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(candidate_workspaces)")}
        if "uploaded_at" not in columns:
            now = int(time.time())
            connection.execute("ALTER TABLE candidate_workspaces ADD COLUMN uploaded_at INTEGER NOT NULL DEFAULT 0")
            connection.execute("ALTER TABLE candidate_workspaces ADD COLUMN expires_at INTEGER NOT NULL DEFAULT 0")
            connection.execute(
                "UPDATE candidate_workspaces SET uploaded_at = ?, expires_at = ?",
                (now, now + DEFAULT_RETENTION * DAY),
            )
        connection.execute(
            "CREATE TABLE IF NOT EXISTS accounts (id TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL, "
            "salt BLOB NOT NULL, password_hash BLOB NOT NULL, retention_days INTEGER NOT NULL)"
        )
        connection.execute(
            "CREATE TABLE IF NOT EXISTS account_sessions (token_hash TEXT PRIMARY KEY, "
            "account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE, expires_at INTEGER NOT NULL)"
        )
        connection.execute(
            "CREATE TABLE IF NOT EXISTS auth_attempts "
            "(client_key TEXT PRIMARY KEY, attempts INTEGER NOT NULL, expires_at INTEGER NOT NULL)"
        )
        connection.execute(
            "CREATE TABLE IF NOT EXISTS account_jobs (account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE, "
            "job_id TEXT NOT NULL, payload TEXT NOT NULL, PRIMARY KEY (account_id, job_id))"
        )
        for table in ("candidate_workspaces", "account_sessions", "auth_attempts"):
            connection.execute(f"CREATE INDEX IF NOT EXISTS {table}_expiry ON {table}(expires_at)")


def purge_expired():
    now = int(time.time())
    with database() as connection:
        for table in ("candidate_workspaces", "account_sessions", "auth_attempts"):
            connection.execute(f"DELETE FROM {table} WHERE expires_at <= ?", (now,))
