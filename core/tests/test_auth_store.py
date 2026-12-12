import sqlite3
import unittest

from citizen.auth import AuthError, AuthStore
from citizen.store import RecordStore


class TestAuth(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.auth = AuthStore(self.db, {"polgarmester", "szolgaltato"})
        self.auth.create_user("polgarmester", "polgarmester", "hosszu-jelszo-123")

    def test_login_and_authenticate(self):
        token = self.auth.login("polgarmester", "hosszu-jelszo-123")
        actor = self.auth.authenticate(token)
        self.assertEqual(actor["role"], "polgarmester")

    def test_wrong_password_rejected(self):
        with self.assertRaises(AuthError):
            self.auth.login("polgarmester", "rossz-jelszo-123")

    def test_unknown_role_rejected(self):
        with self.assertRaises(AuthError):
            self.auth.create_user("x", "szuperadmin", "hosszu-jelszo-123")

    def test_short_password_rejected(self):
        with self.assertRaises(AuthError):
            self.auth.create_user("y", "szolgaltato", "rovid")

    def test_logout_invalidates_session(self):
        token = self.auth.login("polgarmester", "hosszu-jelszo-123")
        self.auth.logout(token)
        with self.assertRaises(AuthError):
            self.auth.authenticate(token)

    def test_password_not_stored_in_plain_text(self):
        row = self.db.execute("SELECT password_hash FROM users").fetchone()
        self.assertNotIn("hosszu-jelszo-123", row[0])


class TestRecordStore(unittest.TestCase):
    def test_import_persists_and_never_overwrites(self):
        db = sqlite3.connect(":memory:")
        store = RecordStore(db)
        record = {"site": "kemping", "period": "2026-11", "metric": "energia",
                  "value": 320000, "unit": "HUF",
                  "lineage": {"file": "a.csv", "row": 2, "sha256": "x" * 64}}
        self.assertEqual(store.save_import([record]), 1)
        changed = dict(record, value=999)
        self.assertEqual(store.save_import([changed]), 0)
        self.assertEqual(store.all_records()[0]["value"], 320000)


if __name__ == "__main__":
    unittest.main()
