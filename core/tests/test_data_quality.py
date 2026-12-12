import unittest

from citizen.data_engineer import import_csv
from citizen.data_quality import quality_report, quality_summary_hu

MESSY = """Telephely;Időszak;Mutató;Érték;Mértékegység
kemping;2026-11;energia;320;ezer Ft
kemping;2026-11;energia;320;ezer Ft
kemping;2026-10;energia;300;ezer Ft
kemping;2026-10;energia;315;ezer Ft
strand;2026-11;energia;2400;ezer Ft
strand;2026-10;energia;12500;kWh
strand;2026-09;energia;-50;ezer Ft
""".encode("utf-8")


def record(site, period, value, unit="HUF", row=2):
    return {"site": site, "period": period, "metric": "energia",
            "value": value, "unit": unit,
            "lineage": {"file": "x.csv", "row": row, "sha256": "h"}}


class TestDataQuality(unittest.TestCase):
    def test_importer_distinguishes_duplicate_and_contradiction(self):
        result = import_csv("rendetlen.csv", MESSY)
        text = " ".join(result.issue_list_hu)
        self.assertIn("pontos duplikátum", text)
        self.assertIn("ELLENTMONDÁS", text)
        self.assertIn("300000", text)
        self.assertIn("315000", text)

    def test_quality_report_on_raw_records(self):
        records = [record("kemping", "2026-11", 320000, row=2),
                   record("kemping", "2026-11", 320000, row=3),
                   record("kemping", "2026-10", 300000, row=4),
                   record("kemping", "2026-10", 315000, row=5),
                   record("strand", "2026-11", 2400000, row=6),
                   record("strand", "2026-10", 12500, unit="kWh", row=7),
                   record("strand", "2026-09", -50000, row=8)]
        report = quality_report(records)
        self.assertEqual(len(report["duplicates"]), 1)
        self.assertEqual(len(report["contradictions"]), 1)
        self.assertEqual(len(report["unit_conflicts"]), 1)
        self.assertEqual(len(report["negatives"]), 1)
        self.assertFalse(report["clean"])
        text = " ".join(quality_summary_hu(report))
        self.assertIn("Ellentmondás", text)
        self.assertIn("Mértékegység-keveredés", text)


if __name__ == "__main__":
    unittest.main()
