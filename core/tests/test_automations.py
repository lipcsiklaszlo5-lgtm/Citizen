import sqlite3
import unittest

from citizen.automations import AutomationStore, evaluate


class TestAutomations(unittest.TestCase):
    def setUp(self):
        self.store = AutomationStore(sqlite3.connect(":memory:"))
        self.anomalies = [{"site": "furdo", "period": "2026-11",
                           "modified_z": 64.3}]
        self.predictions = [{"site": "furdo", "site_name": "Fürdő",
                             "next_period": "2026-12",
                             "breach_probability": 0.8}]
        self.missing = [{"site": "kemping", "period": "2026-10"}]

    def test_alerts_with_staged_tasks(self):
        alerts = evaluate(self.anomalies, self.predictions, self.missing,
                          self.store, now=1_000_000)
        self.assertEqual(len(alerts), 3)
        self.assertTrue(all(a["staged_task"]["approval_required"]
                            for a in alerts))

    def test_cooldown_prevents_spam(self):
        first = evaluate(self.anomalies, [], [], self.store, now=1_000_000)
        second = evaluate(self.anomalies, [], [], self.store,
                          now=1_000_000 + 3600)
        third = evaluate(self.anomalies, [], [], self.store,
                         now=1_000_000 + 25 * 3600)
        self.assertEqual(len(first), 1)
        self.assertEqual(len(second), 0)
        self.assertEqual(len(third), 1)

    def test_low_risk_no_alert(self):
        predictions = [{"site": "furdo", "next_period": "2026-12",
                        "breach_probability": 0.1}]
        self.assertEqual(evaluate([], predictions, [], self.store), [])


if __name__ == "__main__":
    unittest.main()
