import unittest

from citizen.app import ask


class TestEndToEnd(unittest.TestCase):
    def test_master_spec_example_sentence(self):
        result = ask("A fürdő kivételével novemberben ne az őrzést, "
                     "hanem az energiát vizsgáld minden telephelyen!")
        self.assertEqual(result["status"], "done")
        self.assertEqual(result["taskspec"]["exclude_sites"], ["sarkany-furdo"])
        self.assertIn("Vezetői jelentés", result["report_hu"])
        self.assertIn("Kemping", result["report_hu"])
        # Outcome, not just TaskSpec: the excluded site must not appear.
        self.assertNotIn("fürdő", result["report_hu"].lower())

    def test_clarification_instead_of_wrong_answer(self):
        result = ask("Vizsgáld az energiát!")
        self.assertEqual(result["status"], "clarification")
        self.assertIn("időszak", result["question_hu"])


if __name__ == "__main__":
    unittest.main()
