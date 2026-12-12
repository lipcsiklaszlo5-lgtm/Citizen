import unittest

from citizen.app import load_tenant
from citizen.gemini_adapter import scrub_sentence


class TestScrub(unittest.TestCase):
    def setUp(self):
        self.tenant = load_tenant()

    def test_identifiers_removed(self):
        text, _ = scrub_sentence(
            "Írj a polgarmester@nyirbator.hu címre, tel +36 30 123 4567, "
            "adószám 12345678901, vizsgáld az energiát!", self.tenant)
        self.assertNotIn("@", text)
        self.assertNotIn("12345678901", text)
        self.assertNotIn("123 4567", text)

    def test_site_names_become_codes(self):
        text, mapping = scrub_sentence(
            "A kemping kivételével vizsgáld az energiát 2026-11-ben!",
            self.tenant)
        self.assertNotIn("kemping", text.lower())
        self.assertIn("kemping", mapping.values())


if __name__ == "__main__":
    unittest.main()
