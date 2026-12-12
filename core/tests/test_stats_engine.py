import unittest

from citizen.stats_engine import (
    detect_anomalies, forecast_next, modified_z_scores, monte_carlo_budget,
    seasonal_indices, spearman, theil_sen_slope, variance_decomposition,
)


class TestStatsEngine(unittest.TestCase):
    def test_anomaly_detected_with_evidence(self):
        series = [(f"2026-{m:02d}", v) for m, v in
                  enumerate([100, 102, 98, 101, 99, 103, 100, 250], start=1)]
        anomalies = detect_anomalies(series)
        self.assertEqual(len(anomalies), 1)
        self.assertEqual(anomalies[0]["value"], 250)
        self.assertGreater(anomalies[0]["modified_z"], 3.5)
        self.assertEqual(anomalies[0]["method"], "modified_z_mad")

    def test_no_false_anomaly_on_stable_series(self):
        series = [(f"2026-{m:02d}", v) for m, v in
                  enumerate([100, 101, 99, 100, 102, 98], start=1)]
        self.assertEqual(detect_anomalies(series), [])

    def test_theil_sen_robust_to_outlier(self):
        self.assertAlmostEqual(theil_sen_slope([10, 12, 14, 16, 1000]), 2.0)

    def test_forecast_interval_contains_point(self):
        result = forecast_next([100, 110, 120, 130, 140], steps=2)
        self.assertEqual(len(result), 2)
        self.assertAlmostEqual(result[0]["point"], 150, delta=1)
        self.assertLessEqual(result[0]["low"], result[0]["point"])
        self.assertGreaterEqual(result[0]["high"], result[0]["point"])

    def test_monte_carlo_reproducible(self):
        first = monte_carlo_budget(1000000, -10)
        second = monte_carlo_budget(1000000, -10)
        self.assertEqual(first, second)
        self.assertEqual(first["expected"], 900000)
        self.assertLess(first["p10"], first["p50"])
        self.assertLess(first["p50"], first["p90"])

    def test_variance_decomposition_exact(self):
        result = variance_decomposition(100, 10, 120, 12)
        self.assertEqual(result["total_variance"], 440)
        self.assertEqual(result["check"], 0)

    def test_seasonal_indices(self):
        monthly = [(1, 200), (2, 100), (3, 100), (1, 200), (2, 100), (3, 100)]
        indices = seasonal_indices(monthly)
        self.assertGreater(indices[1], indices[2])

    def test_spearman_perfect_and_inverse(self):
        self.assertEqual(spearman([1, 2, 3, 4], [10, 20, 30, 40]), 1.0)
        self.assertEqual(spearman([1, 2, 3, 4], [40, 30, 20, 10]), -1.0)

    def test_modified_z_zero_spread(self):
        scores = modified_z_scores([5, 5, 5, 9])
        self.assertEqual(scores[0], 0.0)


if __name__ == "__main__":
    unittest.main()
