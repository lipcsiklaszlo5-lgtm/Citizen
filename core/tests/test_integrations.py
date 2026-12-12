import json
import unittest
from pathlib import Path

from citizen.integrations import (extract_table_rows, load_plugin_manifest,
                                  task_email_draft, writeback_csv,
                                  writeback_xml)

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


class TestIntegrations(unittest.TestCase):
    def test_table_rows_hungarian_numbers(self):
        text = ("Költségvetési sor 1 234 567 2 345 678\n"
                "Rövid sor 5\n"
                "Energia összesen 60.563.774 19.000.000")
        rows = extract_table_rows(text)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["values"], [1234567, 2345678])

    def test_writeback_formats(self):
        decisions = [{"title": "Energiaaudit", "site": "furdo",
                      "amount_huf": 450000, "status": "jovahagyva"}]
        self.assertIn("Energiaaudit;furdo;450000", writeback_csv(decisions))
        self.assertIn("<osszeg_huf>450000</osszeg_huf>",
                      writeback_xml(decisions))
        draft = task_email_draft({"site": "furdo", "summary": "Csőtörés"})
        self.assertIn("Csőtörés", draft["subject"])

    def test_plugin_manifest_validated(self):
        manifest = json.loads(
            (EXAMPLES / "module_energy.json").read_text())
        loaded = load_plugin_manifest(manifest)
        self.assertEqual(loaded["status"], "validated")
        self.assertIn("analyze_energy", loaded["operations"])


if __name__ == "__main__":
    unittest.main()
