import unittest

from citizen.app import ask, load_tenant
from citizen.scenario import INTERVENTIONS, rank_interventions, simulate_scenario


class TestScenario(unittest.TestCase):
    def test_monte_carlo_reproducible(self):
        bundle = [INTERVENTIONS[0]]
        first = simulate_scenario(1_200_000, bundle)
        second = simulate_scenario(1_200_000, bundle)
        self.assertEqual(first, second)
        self.assertGreater(first["expected_saving"], 0)

    def test_optimizer_respects_budget(self):
        bundles = rank_interventions(1_200_000, "energia",
                                     budget_huf=600_000)
        self.assertTrue(bundles)
        self.assertTrue(all(b["cost_huf"] <= 600_000 for b in bundles))
        self.assertGreaterEqual(bundles[0]["expected_saving"],
                                bundles[-1]["expected_saving"])

    def test_report_has_decision_recommendation(self):
        result = ask("Vizsgáld az energiát 2026-11-ben!", load_tenant())
        self.assertIn("Döntési javaslat", result["report_hu"])
        self.assertIn("megtakarítás", result["report_hu"])


if __name__ == "__main__":
    unittest.main()
