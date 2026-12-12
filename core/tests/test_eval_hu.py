import unittest

from citizen.app import load_tenant
from citizen.eval_hu import load_cases, run_eval


class TestEvalHu(unittest.TestCase):
    def test_dataset_size_and_categories(self):
        cases = load_cases()
        self.assertGreaterEqual(len(cases), 60)
        categories = {c["category"] for c in cases}
        for required in ("tagadas", "kivetel", "idoszak", "szimulacio",
                         "irrelevans", "hiany", "modositas"):
            self.assertIn(required, categories)

    def test_deterministic_baseline(self):
        result = run_eval(load_tenant())
        self.assertEqual(result["total"], len(load_cases()))
        self.assertGreaterEqual(result["accuracy"], 0.95)
        for category in ("tagadas", "kivetel", "irrelevans"):
            self.assertEqual(result["by_category"][category]["accuracy"], 1.0)


if __name__ == "__main__":
    unittest.main()
