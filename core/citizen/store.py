"""Persistent record store: imported data survives restarts, with lineage."""
from __future__ import annotations

import json
import sqlite3


class RecordStore:
    def __init__(self, db: sqlite3.Connection):
        self.db = db
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS records(
              site TEXT, period TEXT, metric TEXT, value REAL, unit TEXT,
              lineage TEXT, PRIMARY KEY(site, period, metric));
            """)

    def save_import(self, records: list[dict]) -> int:
        """Insert imported records; existing keys are kept, never overwritten
        silently. Returns how many were newly stored."""
        stored = 0
        with self.db:
            for record in records:
                cursor = self.db.execute(
                    "INSERT OR IGNORE INTO records VALUES (?,?,?,?,?,?)",
                    (record["site"], record["period"], record["metric"],
                     record["value"], record.get("unit"),
                     json.dumps(record["lineage"], ensure_ascii=False)))
                stored += cursor.rowcount
        return stored

    def all_records(self) -> list[dict]:
        rows = self.db.execute(
            "SELECT site, period, metric, value, unit, lineage FROM records "
            "ORDER BY site, period")
        return [{"site": r[0], "period": r[1], "metric": r[2], "value": r[3],
                 "unit": r[4], "lineage": json.loads(r[5])} for r in rows]
