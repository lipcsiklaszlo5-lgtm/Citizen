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


class GuardrailProvider:
    """Proposes dropping an exclusion; guardrail must reject it."""
    def propose_taskspec(self, sentence, tenant):
        return {"schema_version": 1, "intent": "analyze",
                "focus_metrics": ["energia"], "exclude_metrics": [],
                "include_sites": ["sarkany-furdo"], "exclude_sites": [],
                "period": {"from": "2026-11", "to": "2026-11"}}


class TestGeminiFirst(unittest.TestCase):
    def test_guardrail_rejects_exclusion_drop(self):
        result = ask(
            "A fürdő kivételével vizsgáld az energiát 2026-11-ben!",
            load_tenant(), llm_provider=GuardrailProvider())
        self.assertNotEqual(result["status"], "clarification")
        report = str(result)
        self.assertNotIn("sarkany-furdo", report.split("anomal")[0][-200:])
