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

from citizen.demo_data import demo_month

CORE = Path(__file__).resolve().parents[1]
PORT = 18768
BASE = f"http://127.0.0.1:{PORT}"


def request(method, path, payload=None, token=None, base=BASE):
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(base + path, method=method, data=data, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=8) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


class TestGoalHttp(unittest.TestCase):
    def test_first_start_bootstraps_private_random_pilot_credentials(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = str(Path(tmp) / "pilot.db")
            port = PORT + 1
            base = f"http://127.0.0.1:{port}"
            env = dict(os.environ, CITIZEN_DB=db, CITIZEN_PORT=str(port), CITIZEN_DEMO_DATA="1")
            env.pop("CITIZEN_ADMIN_USER", None)
            env.pop("CITIZEN_ADMIN_PASSWORD", None)
            process = subprocess.Popen([sys.executable, "-m", "citizen.server"],
                cwd=CORE, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                for _ in range(80):
                    try:
                        if request("GET", "/health", base=base)[0] == 200:
                            break
                    except Exception:
                        time.sleep(0.1)
                credential_file = Path(db + ".pilot-credentials.txt")
                self.assertTrue(credential_file.is_file())
                self.assertEqual(credential_file.stat().st_mode & 0o777, 0o600)
                creds = dict(line.split(": ", 1) for line in credential_file.read_text().splitlines()
                             if ": " in line)
                self.assertEqual(creds["User"], "polgarmester")
                status, login = request("POST", "/api/login", {
                    "user": creds["User"], "password": creds["Password"]}, base=base)
                self.assertEqual(status, 200)
                status, pilot = request("GET", "/api/pilot/status", token=login["token"], base=base)
                self.assertEqual(status, 200)
                self.assertTrue(pilot["pilot"]["synthetic"])
            finally:
                process.terminate()
                process.wait(timeout=5)

    def test_authenticated_goal_api_and_restart_persistence(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = str(Path(tmp) / "citizen.db")
            env = dict(os.environ, CITIZEN_DB=db,
                CITIZEN_ADMIN_USER="polgarmester", CITIZEN_ADMIN_PASSWORD="strong-test-password",
                CITIZEN_DEMO_DATA="1", CITIZEN_PORT=str(PORT))

            def start_server():
                process = subprocess.Popen([sys.executable, "-m", "citizen.server"],
                    cwd=CORE, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                for _ in range(80):
                    try:
                        if request("GET", "/health")[0] == 200:
                            return process
                    except Exception:
                        time.sleep(0.1)
                process.terminate()
                process.wait(timeout=5)
                self.fail("Citizen API failed to start")

            process = start_server()
            try:
                period_from, period_to = demo_month()
                sentence = "Nézd meg az önkormányzati épületek hétvégi energiafogyasztását " + period_from[:7] + "-ben"
                status, _ = request("POST", "/api/goals/interpret", {"sentence": sentence})
                self.assertEqual(status, 401)
                status, login = request("POST", "/api/login", {
                    "user": "polgarmester", "password": "strong-test-password"})
                self.assertEqual(status, 200)
                token = login["token"]
                status, pilot = request("GET", "/api/pilot/status", token=token)
                self.assertEqual(status, 200)
                self.assertTrue(pilot["pilot"]["synthetic"])
                self.assertGreater(pilot["pilot"]["object_count"], 80)
                status, operations = request("GET", "/api/operations/summary", token=token)
                self.assertEqual(status, 200)
                self.assertTrue({"city", "logistics", "industrial"} <= set(operations["domain_counts"]))
                status, parsed = request("POST", "/api/goals/interpret", {
                    "sentence": sentence}, token)
                self.assertEqual(status, 200)
                self.assertEqual(parsed["status"], "matched")
                status, run = request("POST", "/api/goals", {
                    "goal_type": parsed["goal_type"], "period_from": parsed["period_from"],
                    "period_to": parsed["period_to"], "facility_ids": []}, token)
                self.assertEqual(status, 200)
                self.assertEqual(run["status"], "completed")
                self.assertTrue(run["audit"]["valid"])
                self.assertEqual(len(run["work_product"]["findings"]), 1)
                self.assertEqual(run["work_product"]["findings"][0]["facility_id"], "city.pilot-school")
                self.assertEqual(run["work_product"]["correlations"][0]["events"][0]["event_id"],
                                 "city.pilot-event-energy")
                status, detail = request("GET", "/api/goals/" + run["run_id"], token=token)
                self.assertEqual(status, 200)
                self.assertEqual(detail["work_product"], run["work_product"])
            finally:
                process.terminate()
                process.wait(timeout=5)

            process = start_server()
            try:
                status, listing = request("GET", "/api/goals", token=token)
                self.assertEqual(status, 200)
                self.assertTrue(any(item["run_id"] == run["run_id"] for item in listing["runs"]))
                status, recovered = request("GET", "/api/goals/" + run["run_id"], token=token)
                self.assertEqual(status, 200)
                self.assertTrue(recovered["audit"]["valid"])
                self.assertEqual(recovered["work_product"], run["work_product"])
            finally:
                process.terminate()
                process.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
