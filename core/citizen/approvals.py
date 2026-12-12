"""Staged approval cards, persisted and single-use.

A proposal is created server-side, decided by a leader role, and can
be decided exactly once. The decision is hash-bound to the proposal
content, so an approved card cannot be replayed with altered data.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from datetime import datetime, timezone

LEADER_ROLES = {"polgarmester", "intezmenyvezeto", "rendszergazda",
                "ugyvezeto", "telephelyvezeto"}


class ApprovalError(Exception):
    pass


class ApprovalStore:
    def __init__(self, db: sqlite3.Connection):
        self.db = db
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS approvals ("
            "id TEXT PRIMARY KEY, title_hu TEXT, payload TEXT, "
            "content_hash TEXT, status TEXT, created_by TEXT, "
            "decided_by TEXT, created_at TEXT, decided_at TEXT)")
        self.db.commit()

    def create(self, title_hu: str, payload: dict, actor: dict) -> dict:
        proposal_id = uuid.uuid4().hex
        content = json.dumps(payload, sort_keys=True, ensure_ascii=False)
        content_hash = hashlib.sha256(content.encode()).hexdigest()
        self.db.execute(
            "INSERT INTO approvals VALUES (?,?,?,?,?,?,?,?,?)",
            (proposal_id, title_hu, content, content_hash, "pending",
             actor.get("id"), None,
             datetime.now(timezone.utc).isoformat(), None))
        self.db.commit()
        return {"id": proposal_id, "title_hu": title_hu,
                "status": "pending", "content_hash": content_hash}

    def decide(self, proposal_id: str, approve: bool, actor: dict) -> dict:
        if actor.get("role") not in LEADER_ROLES:
            raise ApprovalError("Jóváhagyáshoz vezetői jogosultság kell.")
        row = self.db.execute(
            "SELECT payload, content_hash, status FROM approvals WHERE id=?",
            (proposal_id,)).fetchone()
        if row is None:
            raise ApprovalError("Ismeretlen jóváhagyó kártya.")
        payload, content_hash, status = row
        if status != "pending":
            raise ApprovalError("Ez a kártya már el lett döntve.")
        if hashlib.sha256(payload.encode()).hexdigest() != content_hash:
            raise ApprovalError("A kártya tartalma megváltozott, elutasítva.")
        new_status = "approved" if approve else "rejected"
        cursor = self.db.execute(
            "UPDATE approvals SET status=?, decided_by=?, decided_at=? "
            "WHERE id=? AND status='pending'",
            (new_status, actor.get("id"),
             datetime.now(timezone.utc).isoformat(), proposal_id))
        self.db.commit()
        if cursor.rowcount != 1:
            raise ApprovalError("Ez a kártya már el lett döntve.")
        return {"id": proposal_id, "status": new_status,
                "payload": json.loads(payload)}

    def pending(self) -> list[dict]:
        rows = self.db.execute(
            "SELECT id, title_hu, created_by, created_at FROM approvals "
            "WHERE status='pending' ORDER BY created_at").fetchall()
        return [{"id": r[0], "title_hu": r[1], "created_by": r[2],
                 "created_at": r[3]} for r in rows]
