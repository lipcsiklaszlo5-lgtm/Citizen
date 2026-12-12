import unittest

from citizen.operations import build_engine, escalation_level
from citizen.task_engine import ClarificationNeeded


def record(period, value):
    return {"site": "kemping", "period": period, "metric": "energia",
            "value": value, "unit": "HUF",
            "lineage": {"file": "x.csv", "row": 2, "sha256": "h"}}


class TestOperations(unittest.TestCase):
    def setUp(self):
        self.engine = build_engine()
        self.actor = {"id": "polgarmester", "role": "polgarmester",
                      "permission": "admin"}

    def test_dag_order_report(self):
        plan = self.engine.plan("report", {"metric"})
        self.assertEqual(plan, ["load_records", "analyze", "report"])

    def test_execute_report_end_to_end(self):
        context = {"metric": "energia", "period": "2026-11",
                   "tenant_name": "Nyírbátor",
                   "records": [record(f"2026-{m:02d}", v) for m, v in
                               enumerate([300, 310, 305, 315, 900], start=7)]}
        result = self.engine.execute("report", context, self.actor)
        self.assertEqual(result["status"], "done")
        self.assertIn("Vezetői jelentés", result["context"]["report_hu"])

    def test_mutating_operation_staged(self):
        context = {"site": "kemping", "summary": "Csőtörés"}
        result = self.engine.execute("create_task", context, self.actor)
        self.assertEqual(result["status"], "awaiting_approval")
        approved = self.engine.approve_and_execute(
            result["proposal"], context, self.actor)
        self.assertEqual(approved["status"], "done")
        with self.assertRaises(ClarificationNeeded):
            self.engine.approve_and_execute(
                result["proposal"], context, self.actor)

    def test_escalation_levels(self):
        self.assertEqual(
            escalation_level("2026-12-12", "2026-12-12")["level"], 0)
        self.assertEqual(
            escalation_level("2026-12-10", "2026-12-12")["level"], 1)
        self.assertEqual(
            escalation_level("2026-12-01", "2026-12-12")["level"], 3)


if __name__ == "__main__":
    unittest.main()
