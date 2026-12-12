import unittest

from citizen.app import ask, load_tenant
from citizen.prediction import predictions


def record(period, value, site="furdo"):
    return {"site": site, "period": period, "metric": "energia",
            "value": value, "unit": "HUF",
            "lineage": {"file": "x.csv", "row": 2, "sha256": "h"}}


class TestPrediction(unittest.TestCase):
    def test_forecast_and_breach_probability(self):
        records = [record(f"2026-{m:02d}", v) for m, v in
                   enumerate([1180, 1210, 1240, 1250, 1230, 1195, 1205, 2400], start=4)]
        items = predictions(records, "energia")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["next_period"], "2026-12")
        self.assertGreater(items[0]["point"], 1000)
        self.assertTrue(0 <= items[0]["breach_probability"] <= 1)

    def test_report_contains_prediction(self):
        result = ask("Vizsgáld az energiát 2026-11-ben!", load_tenant())
        self.assertIn("Predikció és korai figyelmeztetés",
                      result["report_hu"])
        self.assertIn("valószínűsége", result["report_hu"])

    def test_budget_simulation_without_metric(self):
        result = ask("Szimulálj 10 százalékos költségvetési vágást 2026-11-re!",
                     load_tenant())
        self.assertEqual(result["status"], "done")
        self.assertIn("Monte Carlo", result["report_hu"])


if __name__ == "__main__":
    unittest.main()
