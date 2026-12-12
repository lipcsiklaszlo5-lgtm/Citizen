import unittest

from citizen.app import ask, load_tenant


class FakeProvider:
    def propose_taskspec(self, sentence, tenant):
        return {"schema_version": 1, "intent": "analyze",
                "focus_metrics": ["energia"], "exclude_metrics": [],
                "include_sites": [], "exclude_sites": [],
                "period": {"from": "2026-11", "to": "2026-11"}}


class BrokenProvider:
    def propose_taskspec(self, sentence, tenant):
        raise RuntimeError("down")


class TestLlmFallback(unittest.TestCase):
    def test_llm_only_when_deterministic_asks_back(self):
        result = ask("Valami furcsa kérés novemberre", load_tenant(),
                     llm_provider=FakeProvider())
        self.assertNotEqual(result["status"], "clarification")

    def test_broken_llm_falls_back_to_clarification(self):
        result = ask("Valami furcsa kérés", load_tenant(),
                     llm_provider=BrokenProvider())
        self.assertEqual(result["status"], "clarification")


if __name__ == "__main__":
    unittest.main()
