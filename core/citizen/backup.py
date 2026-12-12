"""Database backup and restore verification (SQLite online backup API)."""
from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path


def backup_database(source_path: str, target_path: str) -> dict:
    source = sqlite3.connect(source_path)
    target = sqlite3.connect(target_path)
    try:
        source.backup(target)
    finally:
        target.close()
        source.close()
    data = Path(target_path).read_bytes()
    return {"path": target_path, "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest()}


def verify_backup(path: str) -> dict:
    db = sqlite3.connect(path)
    try:
        integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
        tables = [r[0] for r in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
    finally:
        db.close()
    return {"integrity": integrity, "tables": tables,
            "ok": integrity == "ok"}
