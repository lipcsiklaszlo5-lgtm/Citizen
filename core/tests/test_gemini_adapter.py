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


class TestEnvLoader(unittest.TestCase):
    def test_user_env_file_loaded(self):
        import os
        import tempfile
        from pathlib import Path
        from unittest import mock

        from citizen.gemini_adapter import GeminiProvider
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / ".config" / "citizen"
            config.mkdir(parents=True)
            (config / "env").write_text(
                "CITIZEN_LLM_PROVIDER=gemini\n"
                "CITIZEN_GEMINI_API_KEY=test-kulcs\n")
            with mock.patch.dict(os.environ, {}, clear=True), \
                    mock.patch("pathlib.Path.home", return_value=Path(tmp)):
                provider = GeminiProvider.from_env()
            self.assertIsNotNone(provider)
