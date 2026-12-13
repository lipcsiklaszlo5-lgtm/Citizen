import json
import sqlite3
import unittest
from datetime import date
from pathlib import Path

from citizen.demo_data import demo_month, seed_demo_city
from citizen.orchestrator import build_citizen_core
from citizen.twin import TwinStore

SPEC = json.loads((Path(__file__).resolve().parents[1] / "examples" / "civitas_ontology.json")
                  .read_text(encoding="utf-8"))
ACTOR = {"id": "pilot-operator", "role": "polgarmester"}


class TestGeneratedCityPilot(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.twin = TwinStore(self.db, SPEC)

    def tearDown(self):
        self.db.close()

    def test_generated_cross_domain_fixture_and_goal_run(self):
        seed = seed_demo_city(self.twin, "pilot-city", today=date(2026, 12, 13))
        self.assertTrue(seed["synthetic"])
        self.assertTrue(seed["audit_valid"])
        self.assertGreater(seed["object_count"], 80)
        self.assertGreater(seed["relationship_count"], 50)
        summary = self.twin.operations_summary("pilot-city", ACTOR)
        self.assertTrue({"city", "logistics", "industrial"} <= set(summary["domain_counts"]))
        self.assertGreaterEqual(len(summary["open_work_orders"]), 1)
        self.assertGreaterEqual(len(summary["recent_high_severity_events"]), 1)
        self.assertGreaterEqual(len(summary["degraded_facilities"]), 1)
        self.assertGreater(summary["synthetic_object_count"], 60)

        runtime = build_citizen_core(self.db, self.twin)
        period_from, period_to = demo_month(date(2026, 12, 13))
        run = runtime.create_goal("pilot-city", "weekend_energy_review", {
            "period_from": period_from, "period_to": period_to, "facility_ids": []}, ACTOR)
        product = run["work_product"]
        self.assertEqual(run["status"], "completed")
        self.assertTrue(run["audit"]["valid"])
        self.assertEqual(len(product["findings"]), 1)
        self.assertEqual(product["findings"][0]["facility_id"], "city.pilot-school")
        self.assertEqual(product["findings"][0]["date"], seed["energy_period"]["anomaly_date"])
        self.assertEqual(product["correlations"][0]["events"][0]["event_id"],
                         "city.pilot-event-energy")
        self.assertIn("DEMO", product["findings"][0]["facility_name"])
        self.assertGreater(len(product["evidence_refs"]), 10)

    def test_seed_is_idempotent(self):
        first = seed_demo_city(self.twin, "pilot-city", today=date(2026, 12, 13))
        audit_count = self.twin.audit_status("pilot-city")["events"]
        second = seed_demo_city(self.twin, "pilot-city", today=date(2026, 12, 13))
        self.assertEqual(first["object_count"], second["object_count"])
        self.assertEqual(second["seeded_sources"], [])
        self.assertEqual(audit_count, self.twin.audit_status("pilot-city")["events"])

    def test_previous_month_bounds_are_complete(self):
        self.assertEqual(demo_month(date(2026, 12, 13)), ("2026-11-01", "2026-11-30"))
        self.assertEqual(demo_month(date(2027, 1, 9)), ("2026-12-01", "2026-12-31"))


if __name__ == "__main__":
    unittest.main()
