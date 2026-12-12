"""Persistent record store with import batches and audit trail.

Imported data survives restarts. Every import is a batch: if a wrong
export was uploaded, the batch can be marked erroneous. Its records
stay stored for audit but are excluded from every analysis, and the
marking itself is written to the persistent audit log.
"""
from __future__ import annotations

import json
import sqlite3
import time
import uuid


class RecordStore:
    def __init__(self, db: sqlite3.Connection):
        self.db = db
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS records(
              site TEXT, period TEXT, metric TEXT, value REAL, unit TEXT,
              lineage TEXT, batch_id TEXT,
              PRIMARY KEY(site, period, metric));
            CREATE TABLE IF NOT EXISTS import_batches(
              id TEXT PRIMARY KEY, file_name TEXT, actor TEXT,
              stored INTEGER, status TEXT, created_at INTEGER,
              marked_by TEXT, marked_at INTEGER, reason TEXT);
            CREATE TABLE IF NOT EXISTS audit_events(
              id INTEGER PRIMARY KEY AUTOINCREMENT, actor TEXT,
              action TEXT, detail TEXT, created_at INTEGER);
            """)
        columns = {row[1] for row in
                   self.db.execute("PRAGMA table_info(records)")}
        if "batch_id" not in columns:
            self.db.execute("ALTER TABLE records ADD COLUMN batch_id TEXT")
        self.db.commit()

    def audit(self, actor: str, action: str, detail: str):
        with self.db:
            self.db.execute(
                "INSERT INTO audit_events(actor,action,detail,created_at) "
                "VALUES (?,?,?,?)",
                (actor, action, detail, int(time.time())))

    def audit_events(self, limit: int = 100) -> list[dict]:
        rows = self.db.execute(
            "SELECT actor, action, detail, created_at FROM audit_events "
            "ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [{"actor": r[0], "action": r[1], "detail": r[2],
                 "created_at": r[3]} for r in rows]

    def save_import(self, records: list[dict], file_name: str = "",
                    actor: str = "") -> int:
        return self.save_import_batch(records, file_name, actor)["stored"]

    def save_import_batch(self, records: list[dict], file_name: str = "",
                          actor: str = "") -> dict:
        batch_id = uuid.uuid4().hex
        stored = 0
        with self.db:
            for record in records:
                cursor = self.db.execute(
                    "INSERT OR IGNORE INTO records VALUES (?,?,?,?,?,?,?)",
                    (record["site"], record["period"], record["metric"],
                     record["value"], record.get("unit"),
                     json.dumps(record["lineage"], ensure_ascii=False),
                     batch_id))
                stored += cursor.rowcount
            self.db.execute(
                "INSERT INTO import_batches VALUES (?,?,?,?, 'active', ?,"
                " NULL, NULL, NULL)",
                (batch_id, file_name, actor, stored, int(time.time())))
        self.audit(actor, "import",
                   f"{file_name}: {stored} rekord, köteg {batch_id[:8]}")
        return {"batch_id": batch_id, "stored": stored}

    def mark_batch_erroneous(self, batch_id: str, actor: str,
                             reason: str = "téves export") -> dict:
        with self.db:
            cursor = self.db.execute(
                "UPDATE import_batches SET status='erroneous', marked_by=?, "
                "marked_at=?, reason=? WHERE id=? AND status='active'",
                (actor, int(time.time()), reason, batch_id))
        if cursor.rowcount == 0:
            raise ValueError("A köteg nem található vagy már megjelölt.")
        self.audit(actor, "import_erroneous",
                   f"Köteg {batch_id[:8]} tévesnek jelölve: {reason}")
        return {"batch_id": batch_id, "status": "erroneous"}

    def import_batches(self) -> list[dict]:
        rows = self.db.execute(
            "SELECT id, file_name, actor, stored, status, created_at, "
            "marked_by, reason FROM import_batches ORDER BY created_at DESC"
        ).fetchall()
        return [{"id": r[0], "file_name": r[1], "actor": r[2],
                 "stored": r[3], "status": r[4], "created_at": r[5],
                 "marked_by": r[6], "reason": r[7]} for r in rows]

    def all_records(self) -> list[dict]:
        rows = self.db.execute(
            "SELECT r.site, r.period, r.metric, r.value, r.unit, r.lineage "
            "FROM records r LEFT JOIN import_batches b ON r.batch_id=b.id "
            "WHERE b.status IS NULL OR b.status='active' "
            "ORDER BY r.site, r.period")
        return [{"site": r[0], "period": r[1], "metric": r[2], "value": r[3],
                 "unit": r[4], "lineage": json.loads(r[5])} for r in rows]
    # God mode: mayor/admin only, enforced by the server role check.
    # Every change writes before/after into the persistent audit log.
    def god_update_record(self, site, period, metric, new_value, actor):
        row = self.db.execute(
            "SELECT value FROM records WHERE site=? AND period=? AND metric=?",
            (site, period, metric)).fetchone()
        if row is None:
            raise ValueError("A rekord nem található.")
        with self.db:
            self.db.execute(
                "UPDATE records SET value=? WHERE site=? AND period=? "
                "AND metric=?", (new_value, site, period, metric))
        self.audit(actor, "god_update",
                   f"{site} {period} {metric}: {row[0]} -> {new_value}")
        return {"site": site, "period": period, "metric": metric,
                "old_value": row[0], "new_value": new_value}

    def god_delete_record(self, site, period, metric, actor):
        row = self.db.execute(
            "SELECT value FROM records WHERE site=? AND period=? AND metric=?",
            (site, period, metric)).fetchone()
        if row is None:
            raise ValueError("A rekord nem található.")
        with self.db:
            self.db.execute(
                "DELETE FROM records WHERE site=? AND period=? AND metric=?",
                (site, period, metric))
        self.audit(actor, "god_delete",
                   f"{site} {period} {metric} törölve, érték volt: {row[0]}")
        return {"deleted": True, "old_value": row[0]}

    def god_delete_batch(self, batch_id, actor):
        row = self.db.execute(
            "SELECT file_name, stored FROM import_batches WHERE id=?",
            (batch_id,)).fetchone()
        if row is None:
            raise ValueError("A köteg nem található.")
        with self.db:
            cursor = self.db.execute(
                "DELETE FROM records WHERE batch_id=?", (batch_id,))
            self.db.execute(
                "UPDATE import_batches SET status='deleted', marked_by=?, "
                "marked_at=? WHERE id=?",
                (actor, int(time.time()), batch_id))
        self.audit(actor, "god_delete_batch",
                   f"Köteg {batch_id[:8]} ({row[0]}) törölve, "
                   f"{cursor.rowcount} rekord")
        return {"batch_id": batch_id, "deleted_records": cursor.rowcount}
