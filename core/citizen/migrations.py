"""Idempotent schema migrations with a recorded version.

Every migration runs once, in order, inside a transaction. Re-running
is a no-op. A database newer than the code is refused, never downgraded.
"""
from __future__ import annotations

import sqlite3

MIGRATIONS = [
    (1, "alap tablak jelolese", "SELECT 1"),
    (2, "login_attempts index",
     "CREATE INDEX IF NOT EXISTS idx_login_attempts "
     "ON login_attempts(user_id, attempted_at)"),
    (3, "records index",
     "CREATE INDEX IF NOT EXISTS idx_records_metric_period "
     "ON records(metric, period)"),
    (4, "events index",
     "CREATE INDEX IF NOT EXISTS idx_events_type ON events(type)"),
]
LATEST = MIGRATIONS[-1][0]


class MigrationError(Exception):
    pass


def current_version(db: sqlite3.Connection) -> int:
    db.execute("CREATE TABLE IF NOT EXISTS schema_migrations("
               "version INTEGER PRIMARY KEY, name TEXT, applied_at TEXT)")
    row = db.execute("SELECT MAX(version) FROM schema_migrations").fetchone()
    return row[0] or 0


def migrate(db: sqlite3.Connection) -> int:
    version = current_version(db)
    if version > LATEST:
        raise MigrationError(
            f"Az adatbázis újabb ({version}), mint a kód ({LATEST}). "
            "Frissítsd a kódot, visszalépés nincs.")
    for number, name, sql in MIGRATIONS:
        if number <= version:
            continue
        # Indexes target tables created by their owning modules; if the
        # table does not exist yet, the index is created on a later run
        # after the module initializes. Record only applied migrations.
        table = {"login_attempts": "login_attempts", "records": "records",
                 "events": "events"}.get(name.split()[0])
        if table and not db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                (table,)).fetchone():
            continue
        with db:
            db.execute(sql)
            db.execute(
                "INSERT INTO schema_migrations VALUES (?,?,datetime('now'))",
                (number, name))
    return current_version(db)
