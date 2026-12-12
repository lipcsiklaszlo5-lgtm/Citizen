import unittest

from citizen.app import ask


class TestAskStoredRecords(unittest.TestCase):
    def test_stored_records_replace_demo(self):
        records = [
            {"site": "kemping", "period": p, "metric": "energia", "value": v,
             "unit": "HUF", "lineage": {"file": "valos.csv", "row": i, "sha256": "x" * 64}}
            for i, (p, v) in enumerate(
                [("2026-09", 100), ("2026-10", 110), ("2026-11", 500)], start=2)]
        result = ask("Novemberben vizsgáld az energiát a kempingben!",
                     stored_records=records)
        self.assertEqual(result["status"], "done")
        self.assertIn("valos.csv", result["report_hu"])


if __name__ == "__main__":
    unittest.main()
