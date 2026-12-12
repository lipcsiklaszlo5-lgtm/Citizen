import sqlite3
import unittest

from citizen.approvals import ApprovalError, ApprovalStore
from citizen.app import load_tenant
from citizen.site_state import site_states


def record(site, period, value):
    return {"site": site, "period": period, "metric": "energia",
            "value": value, "unit": "HUF",
            "lineage": {"file": "x.csv", "row": 2, "sha256": "h"}}


class TestSiteState(unittest.TestCase):
    def test_red_on_anomaly_green_otherwise(self):
        tenant = load_tenant()
        records = [record("sarkany-furdo", f"2026-{m:02d}", v)
                   for m, v in enumerate(
                       [1180, 1210, 1195, 1220, 1205, 1200, 1250, 2400],
                       start=4)]
        states = site_states(tenant, records)
        self.assertEqual(states["sarkany-furdo"]["state"], "red")
        self.assertIn("Anomália", states["sarkany-furdo"]["reason_hu"])
        self.assertEqual(states["kemping"]["state"], "green")

    def test_red_on_open_task(self):
        states = site_states(load_tenant(), [], {"kemping"})
        self.assertEqual(states["kemping"]["state"], "red")


class TestApprovals(unittest.TestCase):
    def setUp(self):
        self.store = ApprovalStore(sqlite3.connect(":memory:"))
        self.leader = {"id": "polgarmester", "role": "polgarmester"}
        self.guard = {"id": "or1", "role": "vagyonor"}

    def test_single_use_decision(self):
        card = self.store.create("Feladat", {"site": "kemping"}, self.guard)
        result = self.store.decide(card["id"], True, self.leader)
        self.assertEqual(result["status"], "approved")
        with self.assertRaises(ApprovalError):
            self.store.decide(card["id"], True, self.leader)

    def test_non_leader_cannot_decide(self):
        card = self.store.create("Feladat", {}, self.guard)
        with self.assertRaises(ApprovalError):
            self.store.decide(card["id"], True, self.guard)


if __name__ == "__main__":
    unittest.main()
