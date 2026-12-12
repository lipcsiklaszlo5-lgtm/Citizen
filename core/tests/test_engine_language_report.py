import json
import unittest
from pathlib import Path

from citizen.frontline import Frontline
from citizen.kernel import Kernel
from citizen.language import guardrail_llm_proposal, parse_hu
from citizen.report import energy_report_hu
from citizen.task_engine import ClarificationNeeded, TaskEngine

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def load(name):
    return json.loads((EXAMPLES / name).read_text(encoding="utf-8"))


def contract(name, requires, provides, mutates=False, permission="read"):
    return {"schema_version": 1, "name": name, "version": "0.1.0",
            "requires": requires, "provides": provides,
            "permission": permission, "mutates": mutates,
            "description": name}


class TestTaskEngine(unittest.TestCase):
    def build(self):
        engine = TaskEngine()
        engine.register(contract("resolve_scope", [], ["scope"]),
                        lambda ctx, actor: {"scope": "all"})
        engine.register(contract("load_data", ["scope"], ["records"]),
                        lambda ctx, actor: {"records": [1, 2]})
        engine.register(contract("make_report", ["records"], ["report"]),
                        lambda ctx, actor: {"report": "kész"})
        engine.register(contract("close_incident", ["report"], ["closed"],
                                 mutates=True, permission="write"),
                        lambda ctx, actor: {"closed": True})
        return engine

    def test_dag_order(self):
        engine = self.build()
        self.assertEqual(engine.plan("make_report", set()),
                         ["resolve_scope", "load_data", "make_report"])

    def test_missing_prerequisite_asks_in_hungarian(self):
        engine = TaskEngine()
        engine.register(contract("make_report", ["period"], ["report"]),
                        lambda ctx, actor: {})
        with self.assertRaises(ClarificationNeeded) as caught:
            engine.plan("make_report", set())
        self.assertIn("Hiányzik", caught.exception.question_hu)

    def test_mutation_is_staged_until_approval(self):
        engine = self.build()
        actor = {"id": "boss", "role": "intezmenyvezeto"}
        result = engine.execute("close_incident", {}, actor)
        self.assertEqual(result["status"], "awaiting_approval")
        self.assertNotIn("closed", result["context"])
        done = engine.approve_and_execute(result["proposal"], result["context"], actor)
        self.assertTrue(done["context"]["closed"])


class TestLanguage(unittest.TestCase):
    def setUp(self):
        self.tenant = load("tenant_nyirbator.json")

    def test_negation_exclusion_period(self):
        spec = parse_hu(
            "A fürdő kivételével novemberben ne az őrzést, hanem az energiát "
            "vizsgáld minden telephelyen!", self.tenant, year=2026)
        self.assertEqual(spec["focus_metrics"], ["energia"])
        self.assertEqual(spec["exclude_metrics"], ["őrzés"])
        self.assertEqual(spec["exclude_sites"], ["sarkany-furdo"])
        self.assertEqual(spec["period"], {"from": "2026-11", "to": "2026-11"})

    def test_missing_period_asks(self):
        with self.assertRaises(ClarificationNeeded):
            parse_hu("Vizsgáld az energiát!", self.tenant)

    def test_guardrail_rejects_llm_ignoring_exclusion(self):
        deterministic = parse_hu(
            "Novemberben ne az őrzést, hanem az energiát vizsgáld!", self.tenant, year=2026)
        bad_proposal = {"schema_version": 1, "intent": "analyze",
                        "focus_metrics": ["őrzés"]}
        with self.assertRaises(ClarificationNeeded):
            guardrail_llm_proposal(bad_proposal, deterministic)


class TestReportAndFrontline(unittest.TestCase):
    def test_report_is_deterministic_hungarian_with_source(self):
        text = energy_report_hu(
            "Nyírbátor", "2026-11",
            [{"site": "sárkány fürdő", "value": 2_400_000, "median": 1_250_000,
              "deviation_ratio": 0.92,
              "lineage": {"file": "energia.csv", "row": 4}}],
            [{"site": "kemping", "period": "2026-10"}])
        self.assertIn("92%-kal magasabb", text)
        self.assertIn("energia.csv, 4. sor", text)
        self.assertIn("nem becsüljük", text)

    def test_frontline_night_to_morning_brief(self):
        kernel = Kernel(load("model_nyirbator.json"))
        frontline = Frontline(kernel, "Nyírbátor")
        guard = {"id": "or-1", "role": "szolgaltato"}
        frontline.record_event(guard, "kemping", "Vízszivárgás a vizesblokknál")
        frontline.record_event(guard, "muvelodesi-haz", "Riasztás, téves jelzés")
        brief = frontline.morning_brief("2026-12-13")
        self.assertIn("Éjszakai események (2)", brief)
        self.assertIn("Nyitott feladatok (2)", brief)
        self.assertTrue(kernel.verify_chain())


if __name__ == "__main__":
    unittest.main()
