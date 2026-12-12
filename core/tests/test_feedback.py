import sqlite3
import unittest

from citizen.feedback import FeedbackStore, update_elasticity


class TestFeedback(unittest.TestCase):
    def setUp(self):
        self.store = FeedbackStore(sqlite3.connect(":memory:"))

    def test_backtesting(self):
        fid = self.store.log_forecast("furdo", "energia", "2026-12",
                                      1_269_167, 1_231_632, 1_306_701)
        scored = self.store.score_forecast(fid, 1_280_000)
        self.assertTrue(scored["band_hit"])
        summary = self.store.backtest_summary()
        self.assertEqual(summary["band_hit_rate"], 1.0)
        self.assertIn("sávtalálat", summary["summary_hu"])

    def test_decision_realization(self):
        did = self.store.log_decision("Energiaaudit csomag", 2_046_139)
        result = self.store.score_decision(did, 1_800_000)
        self.assertAlmostEqual(result["realization_rate"], 0.8797, places=3)

    def test_elasticity_shrinkage(self):
        updated = update_elasticity(0.35, 0.9)
        self.assertGreater(updated, 0.35)
        self.assertLess(updated, 0.9)

    def test_model_registry_drift(self):
        self.store.register_model_eval("gemini-2.5-flash", "eval_hu", 59, 61)
        self.store.register_model_eval("gemini-2.5-flash", "eval_hu", 57, 61)
        drift = self.store.model_drift("gemini-2.5-flash", "eval_hu")
        self.assertEqual(drift["drift"], -2)


if __name__ == "__main__":
    unittest.main()
