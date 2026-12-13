import hashlib
import hmac
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
PORT = 18767


def request(method, path, payload=None, headers=None):
    data = json.dumps(payload, separators=(",", ":")).encode() if payload is not None else None
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", method=method,
        data=data, headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=6) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


class TestTwinHttp(unittest.TestCase):
    def test_authenticated_graph_map_and_signed_iot_ingestion(self):
        with tempfile.TemporaryDirectory() as tmp:
            secret = "connector-secret-for-tests-" + "x" * 20
            env = dict(os.environ, CITIZEN_DB=str(Path(tmp) / "citizen.db"),
                CITIZEN_ADMIN_USER="polgarmester", CITIZEN_ADMIN_PASSWORD="strong-test-password",
                CITIZEN_PORT=str(PORT),
                CITIZEN_CONNECTOR_SECRETS=json.dumps({"sensor-gateway": secret}))
            process = subprocess.Popen([sys.executable, "-m", "citizen.server"],
                cwd=CORE, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                for _ in range(60):
                    try:
                        status, _ = request("GET", "/health")
                        if status == 200:
                            break
                    except Exception:
                        time.sleep(0.1)
                status, _ = request("GET", "/api/twin/graph")
                self.assertEqual(status, 401)
                status, raw = request("POST", "/api/login", {
                    "user": "polgarmester", "password": "strong-test-password"})
                self.assertEqual(status, 200)
                token = json.loads(raw)["token"]
                auth = {"Authorization": "Bearer " + token}
                status, raw = request("GET", "/api/twin/graph", headers=auth)
                graph = json.loads(raw)
                self.assertEqual(status, 200)
                self.assertTrue(graph["objects"])
                self.assertTrue(graph["audit"]["valid"])
                self.assertIn("domain", graph["objects"][0])
                status, raw = request("GET", "/api/map", headers=auth)
                self.assertEqual(json.loads(raw)["type"], "FeatureCollection")
                page = request("GET", "/")[1].decode()
                self.assertIn("Ontológiai gráf", page)
                self.assertIn("/leaflet/leaflet.js", page)
                self.assertEqual(request("GET", "/leaflet/leaflet.js")[0], 200)

                payload = {"source_kind": "iot", "observations": [{
                    "id": "pressure-001", "target_id": "city.sarkany-furdo",
                    "metric": "pressure", "value": 3.5, "unit": "bar",
                    "observed_at": "2026-12-13T10:00:00Z"}]}
                body = json.dumps(payload, separators=(",", ":")).encode()
                timestamp = str(int(time.time()))
                nonce = "delivery-id-20261213-0001"
                signature = "sha256=" + hmac.new(secret.encode(),
                    timestamp.encode() + b"." + nonce.encode() + b"." + body,
                    hashlib.sha256).hexdigest()
                headers = {"X-Citizen-Connector": "sensor-gateway",
                    "X-Citizen-Timestamp": timestamp, "X-Citizen-Nonce": nonce,
                    "X-Citizen-Signature": signature}
                req = urllib.request.Request(f"http://127.0.0.1:{PORT}/api/twin/connectors/ingest",
                    method="POST", data=body,
                    headers={"Content-Type": "application/json", **headers})
                with urllib.request.urlopen(req, timeout=6) as response:
                    self.assertEqual(response.status, 200)
                    self.assertEqual(json.loads(response.read())["objects"], 1)
                replay = urllib.request.Request(f"http://127.0.0.1:{PORT}/api/twin/connectors/ingest",
                    method="POST", data=body,
                    headers={"Content-Type": "application/json", **headers})
                try:
                    urllib.request.urlopen(replay, timeout=6)
                    self.fail("duplicate signed delivery must be rejected")
                except urllib.error.HTTPError as error:
                    self.assertEqual(error.code, 400)
                status, raw = request("GET", "/api/twin/graph", headers=auth)
                graph = json.loads(raw)
                self.assertTrue(any(node["type"] == "Observation" for node in graph["objects"]))
                self.assertTrue(graph["audit"]["valid"])
                status, raw = request("GET", "/api/twin/sources", headers=auth)
                self.assertEqual(status, 200)
                self.assertTrue(any(source["source_id"] == "sensor-gateway"
                                    for source in json.loads(raw)["sources"]))
            finally:
                process.terminate()
                process.wait(timeout=5)

    def test_signed_ingestion_rejects_modified_body_and_stale_timestamp(self):
        with tempfile.TemporaryDirectory() as tmp:
            secret = "connector-secret-for-tests-" + "y" * 20
            env = dict(os.environ, CITIZEN_DB=str(Path(tmp) / "citizen.db"),
                CITIZEN_ADMIN_USER="polgarmester", CITIZEN_ADMIN_PASSWORD="strong-test-password",
                CITIZEN_PORT=str(PORT), CITIZEN_CONNECTOR_SECRETS=json.dumps({"sensor-gateway": secret}))
            process = subprocess.Popen([sys.executable, "-m", "citizen.server"],
                cwd=CORE, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                for _ in range(60):
                    try:
                        if request("GET", "/health")[0] == 200:
                            break
                    except Exception:
                        time.sleep(0.1)
                body = b'{"source_kind":"iot","observations":[]}'
                timestamp = str(int(time.time()) - 301)
                nonce = "stale-delivery-2026-0001"
                signature = "sha256=" + hmac.new(secret.encode(),
                    timestamp.encode() + b"." + nonce.encode() + b"." + body,
                    hashlib.sha256).hexdigest()
                headers = {"Content-Type": "application/json", "X-Citizen-Connector": "sensor-gateway",
                    "X-Citizen-Timestamp": timestamp, "X-Citizen-Nonce": nonce,
                    "X-Citizen-Signature": signature}
                req = urllib.request.Request(f"http://127.0.0.1:{PORT}/api/twin/connectors/ingest",
                    method="POST", data=body, headers=headers)
                try:
                    urllib.request.urlopen(req, timeout=6)
                    self.fail("stale signed connector call must be rejected")
                except urllib.error.HTTPError as error:
                    self.assertEqual(error.code, 401)
            finally:
                process.terminate()
                process.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
