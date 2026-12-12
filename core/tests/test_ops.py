import sqlite3
import unittest

from citizen.auth import AuthError, AuthStore
from citizen.frontline import Frontline
from citizen.kernel import Kernel
import json
from pathlib import Path

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


class TestPasswordReset(unittest.TestCase):
    def setUp(self):
        self.auth = AuthStore(sqlite3.connect(":memory:"),
                              {"polgarmester"})
        self.auth.create_user("polgarmester", "polgarmester",
                              "regi-hosszu-jelszo")

    def test_reset_single_use_and_sessions_revoked(self):
        session = self.auth.login("polgarmester", "regi-hosszu-jelszo")
        token = self.auth.create_password_reset("polgarmester")
        self.auth.reset_password(token, "uj-hosszu-jelszo-123")
        with self.assertRaises(AuthError):
            self.auth.reset_password(token, "masik-jelszo-12345")
        with self.assertRaises(AuthError):
            self.auth.authenticate(session)
        self.assertTrue(self.auth.login("polgarmester",
                                        "uj-hosszu-jelszo-123"))


class TestOfflineIdempotency(unittest.TestCase):
    def test_retried_event_not_duplicated(self):
        model = json.loads((EXAMPLES / "model_nyirbator.json").read_text())
        kernel = Kernel(model)
        frontline = Frontline(kernel, "Nyírbátor")
        actor = {"id": "or1", "role": "szolgaltato"}
        first = frontline.record_event(
            actor, "kemping", "Csőtörés", client_event_id="tel-001")
        retry = frontline.record_event(
            actor, "kemping", "Csőtörés", client_event_id="tel-001")
        self.assertEqual(first["incident"], retry["incident"])
        self.assertTrue(retry["duplicate"])
        self.assertEqual(len(kernel.list_objects("Incident")), 1)


if __name__ == "__main__":
    unittest.main()
