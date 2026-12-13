import json
import sqlite3
import unittest
from unittest.mock import patch
from datetime import date, timedelta
from pathlib import Path

from citizen.orchestrator import (CapabilityResult, GoalAccessError, GoalError,
                                  build_citizen_core, interpret_goal_hu)
import citizen.orchestrator as orchestrator
from citizen.twin import TwinStore

SPEC = json.loads((Path(__file__).resolve().parents[1] / "examples" / "civitas_ontology.json")
                  .read_text(encoding="utf-8"))
TENANT = "budapest-demo"
LEADER = {"id": "leader-1", "role": "polgarmester"}
OTHER = {"id": "other-1", "role": "intezmenyvezeto"}


def provenance(ref, at):
    return {"source_ref": ref, "observed_at": at,
            "valid_time": {"from": at, "to": None},
            "confidence": 0.95, "verification": "observed"}


class TestCitizenCoreGoalWorkflow(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.twin = TwinStore(self.db, SPEC)
        self.runtime = build_citizen_core(self.db, self.twin)
        self.twin.put_graph(TENANT, LEADER, "city-gis", "gis", {
            "objects": [{"id": "city.school", "type": "Facility", "state": "operational",
                "props": {"name": "Központi iskola", "facility_kind": "building"},
                "provenance": provenance("gis://city/school", "2026-08-01T08:00:00Z")}],
            "relationships": []})
        observations = []
        day = date(2026, 9, 5)
        while day <= date(2026, 11, 28):
            if day.weekday() == 5:
                value = 200.0 if day == date(2026, 11, 14) else 100.0
                observations.append({"id": f"energy-{day.isoformat()}",
                    "target_id": "city.school", "metric": "energy_consumption",
                    "value": value, "unit": "kWh", "observed_at": f"{day.isoformat()}T12:00:00Z"})
            day += timedelta(days=1)
        self.twin.ingest_observations(TENANT, LEADER, "school-meter", observations)
        event_at = "2026-11-14T13:00:00Z"
        self.twin.put_graph(TENANT, LEADER, "incident-feed", "manual", {
            "objects": [{"id": "event.boiler", "type": "Event",
                "props": {"name": "Kazánriasztás", "occurred_at": event_at, "severity": "high"},
                "provenance": provenance("incident://boiler/14", event_at)}],
            "relationships": [{"source": "event.boiler", "type": "affects",
                                "target": "city.school"}]})

    def tearDown(self):
        self.db.close()

    def test_full_goal_to_ontology_capability_evidence_durable_audit(self):
        parsed = interpret_goal_hu(
            "Nézd meg, melyik önkormányzati épületben volt rendellenesen magas a hétvégi energiafogyasztás 2026-11-01 és 2026-11-30 között")
        self.assertEqual(parsed["status"], "matched")
        self.assertEqual(parsed["period_from"], "2026-11-01")
        self.assertEqual(parsed["period_to"], "2026-11-30")

        run = self.runtime.create_goal(TENANT, parsed["goal_type"], {
            "period_from": parsed["period_from"], "period_to": parsed["period_to"],
            "facility_ids": []}, LEADER)
        self.assertEqual(run["status"], "completed")
        self.assertTrue(run["audit"]["valid"])
        self.assertIn("goal.created", [event["kind"] for event in run["audit"]["event_log"]])
        self.assertIn("goal.completed", [event["kind"] for event in run["audit"]["event_log"]])
        self.assertEqual([step["capability"] for step in run["steps"]], [
            "resolve_facilities", "load_city_evidence", "detect_weekend_energy",
            "correlate_events", "assess_actions", "assemble_work_product"])
        product = run["work_product"]
        self.assertEqual(product["facility_count"], 1)
        self.assertEqual(len(product["findings"]), 1)
        finding = product["findings"][0]
        self.assertEqual(finding["facility_id"], "city.school")
        self.assertEqual(finding["date"], "2026-11-14")
        self.assertEqual(product["correlations"][0]["events"][0]["event_id"], "event.boiler")
        self.assertIn("nem bizonyított ok-okozat", product["summary_hu"])
        self.assertEqual(product["action_assessments"][0]["status"], "human_review_recommended")
        self.assertTrue(any(ref["object_id"] == "event.boiler" for ref in product["evidence_refs"]))
        self.assertTrue(all(step["evidence_count"] >= 1 for step in run["steps"]
                            if step["capability"] in {"resolve_facilities", "load_city_evidence",
                                                       "detect_weekend_energy", "correlate_events"}))

        # Reconstructing the runtime over the same persistent store preserves the run and chain.
        restarted = build_citizen_core(self.db, self.twin)
        recovered = restarted.get_run(TENANT, run["run_id"], LEADER)
        self.assertEqual(recovered["work_product"], product)
        self.assertTrue(recovered["audit"]["valid"])
        self.assertGreaterEqual(recovered["audit"]["events"], 14)
        self.assertEqual(restarted.list_runs(TENANT, LEADER)[0]["run_id"], run["run_id"])

    def test_cross_owner_run_is_forbidden(self):
        run = self.runtime.create_goal(TENANT, "weekend_energy_review", {
            "period_from": "2026-11-01", "period_to": "2026-11-30", "facility_ids": []}, LEADER)
        with self.assertRaises(GoalAccessError):
            self.runtime.get_run(TENANT, run["run_id"], OTHER)
        with self.assertRaises(GoalError):
            self.runtime.get_run("another-tenant", run["run_id"], LEADER)

    def test_goal_router_asks_for_period_and_rejects_unbounded_request(self):
        missing = interpret_goal_hu("Vizsgáld meg az önkormányzati épületek hétvégi energiafogyasztását")
        self.assertEqual(missing["status"], "clarification")
        self.assertEqual(missing["suggestions"], [30, 90])
        self.assertEqual(interpret_goal_hu("Készíts egy költségvetési jelentést")['status'], "not_goal")
        with self.assertRaises(GoalError):
            interpret_goal_hu("x" * 4001)

    def test_mutation_waits_for_durable_leader_approval_then_resumes(self):
        contract = {"schema_version": 1, "name": "assemble_work_product", "version": "1.0.0",
            "requires": ["tenant_id"], "provides": ["work_product"],
            "permission": "write", "mutates": True,
            "description": "Tesztművelet, amely csak jóváhagyás után fut."}
        self.runtime.catalog.contracts["assemble_work_product"] = contract
        self.runtime.catalog.handlers["assemble_work_product"] = (
            lambda inputs, actor, execution_id:
                CapabilityResult({"work_product": {"summary_hu": "Végrehajtva"}}, []))
        with patch.dict(orchestrator._GOALS, {"test_approval": ["work_product"]}):
            waiting = self.runtime.create_goal(TENANT, "test_approval", {
                "period_from": "2026-11-01", "period_to": "2026-11-30", "facility_ids": []}, LEADER)
            self.assertEqual(waiting["status"], "awaiting_approval")
            self.assertTrue(waiting["audit"]["valid"])
            approval_id = waiting["steps"][0]["approval_id"]
            with self.assertRaises(GoalAccessError):
                self.runtime.decide_approval(TENANT, waiting["run_id"], approval_id, True, OTHER)
            approved = self.runtime.decide_approval(TENANT, waiting["run_id"], approval_id, True, LEADER)
            self.assertEqual(approved["status"], "paused")
            self.assertTrue(approved["audit"]["valid"])
            completed = self.runtime.resume(TENANT, waiting["run_id"], LEADER)
            self.assertEqual(completed["status"], "completed")
            self.assertEqual(completed["work_product"]["summary_hu"], "Végrehajtva")
            self.assertTrue(completed["audit"]["valid"])

    def test_context_or_step_tampering_is_detected_and_blocks_resume(self):
        run = self.runtime.create_goal(TENANT, "weekend_energy_review", {
            "period_from": "2026-11-01", "period_to": "2026-11-30", "facility_ids": []}, LEADER)
        self.db.execute("UPDATE goal_runs SET result_json=? WHERE tenant_id=? AND run_id=?",
                        ("{bad json", TENANT, run["run_id"]))
        damaged = self.runtime.get_run(TENANT, run["run_id"], LEADER)
        self.assertFalse(damaged["audit"]["valid"])
        with self.assertRaisesRegex(GoalError, "integritása sérült"):
            self.runtime.run(TENANT, run["run_id"], LEADER)


if __name__ == "__main__":
    unittest.main()
