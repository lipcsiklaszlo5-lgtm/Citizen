"""Dataset versioning and scenario branching.

Every import is an immutable version with a content hash and a
parent pointer. A scenario branch forks a version; diffs compare
branches record by record; rollback moves the head pointer without
deleting history. This is data treated like code.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
import uuid


def _content_hash(records: list[dict]) -> str:
    canonical = json.dumps(records, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class DatasetStore:
    def __init__(self, db: sqlite3.Connection):
        self.db = db
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS dataset_versions(
              version_id TEXT PRIMARY KEY, branch TEXT, parent_id TEXT,
              content_hash TEXT, records_json TEXT, created_at INTEGER,
              note TEXT);
            CREATE TABLE IF NOT EXISTS dataset_heads(
              branch TEXT PRIMARY KEY, version_id TEXT);
            """)
        self.db.commit()

    def commit(self, records: list[dict], branch: str = "main",
               note: str = "") -> dict:
        parent = self.head(branch)
        version_id = uuid.uuid4().hex[:16]
        content_hash = _content_hash(records)
        with self.db:
            self.db.execute(
                "INSERT INTO dataset_versions VALUES (?,?,?,?,?,?,?)",
                (version_id, branch, parent, content_hash,
                 json.dumps(records, ensure_ascii=False),
                 int(time.time()), note))
            self.db.execute(
                "INSERT OR REPLACE INTO dataset_heads VALUES (?,?)",
                (branch, version_id))
        return {"version_id": version_id, "branch": branch,
                "parent_id": parent, "content_hash": content_hash,
                "record_count": len(records)}

    def head(self, branch: str = "main") -> str | None:
        row = self.db.execute(
            "SELECT version_id FROM dataset_heads WHERE branch=?",
            (branch,)).fetchone()
        return row[0] if row else None

    def records(self, version_id: str) -> list[dict]:
        row = self.db.execute(
            "SELECT records_json FROM dataset_versions WHERE version_id=?",
            (version_id,)).fetchone()
        if row is None:
            raise ValueError(f"unknown dataset version: {version_id}")
        return json.loads(row[0])

    def branch(self, new_branch: str, from_branch: str = "main") -> dict:
        source = self.head(from_branch)
        if source is None:
            raise ValueError("nothing to branch from")
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO dataset_heads VALUES (?,?)",
                (new_branch, source))
        return {"branch": new_branch, "version_id": source}

    def rollback(self, branch: str, version_id: str) -> dict:
        self.records(version_id)  # must exist
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO dataset_heads VALUES (?,?)",
                (branch, version_id))
        return {"branch": branch, "version_id": version_id}

    def diff(self, left_version: str, right_version: str) -> dict:
        def keyed(records):
            return {(r["site"], r["period"], r["metric"]): r["value"]
                    for r in records}
        left, right = keyed(self.records(left_version)), \
            keyed(self.records(right_version))
        added = [k for k in right if k not in left]
        removed = [k for k in left if k not in right]
        changed = [{"key": k, "from": left[k], "to": right[k]}
                   for k in left if k in right and left[k] != right[k]]
        return {"added": added, "removed": removed, "changed": changed}

    def history(self, branch: str = "main") -> list[dict]:
        rows = self.db.execute(
            "SELECT version_id, parent_id, content_hash, created_at, note "
            "FROM dataset_versions WHERE branch=? ORDER BY created_at",
            (branch,)).fetchall()
        return [{"version_id": r[0], "parent_id": r[1],
                 "content_hash": r[2], "created_at": r[3], "note": r[4]}
                for r in rows]
