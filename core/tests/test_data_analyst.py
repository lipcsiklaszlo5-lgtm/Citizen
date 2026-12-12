import unittest

from citizen.analyst import anomalies, missing_periods, simulate_budget, sla_reconciliation
from citizen.data_engineer import import_csv

MESSY = """Telephely;Időszak;Mutató;Érték;Mértékegység;Név
Sárkány Fürdő;2026-09;energia;1 200;ezer Ft;Kiss János
Sárkány Fürdő;2026-10;energia;1 250;ezer Ft;Kiss János
Sárkány Fürdő;2026-11;energia;2 400;ezer Ft;Kiss János
Sárkány Fürdő;2026-11;energia;2 400;ezer Ft;Kiss János
Kemping;2026-09;energia;300;ezer Ft;Nagy Éva
Kemping;2026-10;energia;sok;ezer Ft;Nagy Éva
Kemping;2026-11;energia;320;zsák;Nagy Éva
""".encode("utf-8")


class TestDataEngineer(unittest.TestCase):
    def setUp(self):
        self.result = import_csv("energia.csv", MESSY)

    def test_pii_dropped_at_gate(self):
        self.assertEqual(self.result.dropped_pii_columns, ["Név"])
        for record in self.result.records:
            self.assertNotIn("Kiss", str(record))

    def test_units_normalized_and_lineage_kept(self):
        first = self.result.records[0]
        self.assertEqual(first["value"], 1_200_000)
        self.assertEqual(first["unit"], "HUF")
        self.assertEqual(first["lineage"]["row"], 2)
        self.assertEqual(len(first["lineage"]["sha256"]), 64)

    def test_quarantine_never_silent(self):
        issues = " ".join(self.result.issue_list_hu)
        self.assertIn("duplikátum", issues)
        self.assertIn("értelmezhetetlen", issues)
        self.assertIn("ismeretlen mértékegység", issues)
        self.assertEqual(len(self.result.records), 4)


class TestAnalyst(unittest.TestCase):
    def setUp(self):
        self.records = import_csv("energia.csv", MESSY).records

    def test_anomaly_found(self):
        found = anomalies(self.records, "energia")
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["period"], "2026-11")
        self.assertGreater(found[0]["deviation_ratio"], 0.3)

    def test_missing_periods(self):
        missing = missing_periods(self.records, "energia",
                                  ["2026-09", "2026-10", "2026-11"])
        self.assertEqual([(m["site"], m["period"]) for m in missing],
                         [("kemping", "2026-10"), ("kemping", "2026-11")])

    def test_sla_breach(self):
        rows = sla_reconciliation({"strand": 1000, "kemping": 500},
                                  {"strand": 1000, "kemping": 420})
        self.assertFalse(rows[1]["breach"])  # kemping sorted after? check by site
        by_site = {r["site"]: r for r in rows}
        self.assertTrue(by_site["kemping"]["breach"])
        self.assertEqual(by_site["kemping"]["fulfillment_ratio"], 0.84)

    def test_simulation(self):
        rows = simulate_budget(self.records, "energia", -0.1)
        furdo = next(r for r in rows if "fürdő" in r["site"])
        self.assertEqual(furdo["current"], 4_850_000)
        self.assertEqual(furdo["simulated"], 4_365_000)


if __name__ == "__main__":
    unittest.main()
