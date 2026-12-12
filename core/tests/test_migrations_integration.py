import base64
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path

from citizen.migrations import MigrationError, migrate
from citizen.store import RecordStore

CORE = Path(__file__).resolve().parent.parent


class TestMigrations(unittest.TestCase):
    def test_idempotent_and_versioned(self):
        db = sqlite3.connect(":memory:")
        RecordStore(db)
        first = migrate(db)
        second = migrate(db)
        self.assertEqual(first, second)
        self.assertGreaterEqual(first, 3)

    def test_newer_database_refused(self):
        db = sqlite3.connect(":memory:")
        migrate(db)
        db.execute("INSERT INTO schema_migrations VALUES (999,'jovo',datetime('now'))")
        db.commit()
        with self.assertRaises(MigrationError):
            migrate(db)


def call(method, path, payload=None, token=None):
    request = urllib.request.Request(
        f"http://127.0.0.1:18765{path}", method=method,
        data=json.dumps(payload).encode() if payload is not None else None,
        headers={"Content-Type": "application/json",
                 **({"Authorization": f"Bearer {token}"} if token else {})})
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


class TestHttpIntegration(unittest.TestCase):
    def test_full_chain(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, CITIZEN_DB=str(Path(tmp) / "citizen.db"),
                       CITIZEN_ADMIN_USER="polgarmester",
                       CITIZEN_ADMIN_PASSWORD="hosszu-jelszo-123",
                       CITIZEN_PORT="18765")
            proc = subprocess.Popen(
                [sys.executable, "-m", "citizen.server"], cwd=CORE, env=env,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                for _ in range(50):
                    try:
                        status, body = call("GET", "/health")
                        break
                    except Exception:
                        time.sleep(0.1)
                self.assertEqual(body["status"], "ok")
                status, _ = call("POST", "/api/ask", {"sentence": "x"})
                self.assertEqual(status, 401)
                status, body = call("POST", "/api/login",
                                    {"user": "polgarmester",
                                     "password": "hosszu-jelszo-123"})
                self.assertEqual(status, 200)
                token = body["token"]
                csv_data = ("Telephely;Időszak;Mutató;Érték;Mértékegység\n"
                            "kemping;2026-09;energia;100;ezer Ft\n"
                            "kemping;2026-10;energia;110;ezer Ft\n"
                            "kemping;2026-11;energia;500;ezer Ft\n").encode()
                status, body = call("POST", "/api/import", {
                    "file_name": "energia.csv",
                    "content_base64": base64.b64encode(csv_data).decode()}, token)
                self.assertEqual((status, body["stored"]), (200, 3))
                status, body = call("POST", "/api/ask", {
                    "sentence": "Novemberben vizsgáld az energiát a kempingben!"}, token)
                self.assertEqual(body["status"], "done")
                self.assertIn("energia.csv", body["report_hu"])
                status, body = call("POST", "/api/frontline/event", {
                    "site": "kemping", "summary": "Vízszivárgás"}, token)
                self.assertEqual(status, 200)
                status, body = call("GET", "/api/frontline/brief", token=token)
                self.assertIn("Vízszivárgás", body["brief_hu"])
                status, body = call("GET", "/api/map", token=token)
                self.assertEqual(body["type"], "FeatureCollection")
            finally:
                proc.terminate()
                proc.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
