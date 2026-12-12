import unittest

from citizen.app import DEMO_CSV, _fold, _site_resolver, load_tenant
from citizen.dashboard import dashboard_payload
from citizen.data_engineer import import_csv


class TestDashboard(unittest.TestCase):
    def test_payload_has_prediction_and_decisions(self):
        tenant = load_tenant()
        records = import_csv("demo.csv", DEMO_CSV).records
        by_spelling, _ = _site_resolver(tenant)
        records = [r | {"site": by_spelling.get(_fold(r["site"]), r["site"])}
                   for r in records]
        payload = dashboard_payload(tenant, records)
        self.assertTrue(payload["predictions"])
        self.assertTrue(payload["decisions"])
        self.assertGreaterEqual(payload["kpi"]["anomaly_count"], 1)
        self.assertTrue(payload["series"])


if __name__ == "__main__":
    unittest.main()
