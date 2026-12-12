import sqlite3
import tempfile
import unittest
from pathlib import Path

from citizen.auth import AuthError, AuthStore
from citizen.backup import backup_database, verify_backup
from citizen.store import RecordStore


class TestProductionHardening(unittest.TestCase):
    def test_login_throttling(self):
        auth = AuthStore(sqlite3.connect(":memory:"), {"polgarmester"})
        auth.create_user("polgarmester", "polgarmester", "hosszu-jelszo-123")
        for _ in range(5):
            with self.assertRaises(AuthError):
                auth.login("polgarmester", "rossz-jelszo-123")
        with self.assertRaises(AuthError) as caught:
            auth.login("polgarmester", "hosszu-jelszo-123")
        self.assertIn("15 perc", str(caught.exception))

    def test_backup_and_verify(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = str(Path(tmp) / "citizen.db")
            target = str(Path(tmp) / "backup.db")
            db = sqlite3.connect(source)
            RecordStore(db).save_import([{
                "site": "kemping", "period": "2026-11", "metric": "energia",
                "value": 1, "unit": "HUF",
                "lineage": {"file": "a.csv", "row": 2, "sha256": "x" * 64}}])
            db.close()
            result = backup_database(source, target)
            self.assertGreater(result["bytes"], 0)
            verified = verify_backup(target)
            self.assertTrue(verified["ok"])
            self.assertIn("records", verified["tables"])


if __name__ == "__main__":
    unittest.main()
