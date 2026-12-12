"""Regression tests from the 2026-12-12 robustness audit.

Each test pins a bug that the original 37 tests did not catch, most
importantly: an excluded site reappearing in the report under its
display name, and a forged/replayed approval executing a mutation.
"""
import io
import json
import unittest
import zipfile
from pathlib import Path

from citizen.app import ask
from citizen.data_engineer import import_csv, import_xlsx
from citizen.kernel import Kernel, Rejected
from citizen.language import parse_hu
from citizen.task_engine import ClarificationNeeded, TaskEngine

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def load(name):
    return json.loads((EXAMPLES / name).read_text(encoding="utf-8"))


class TestEndToEndScope(unittest.TestCase):
    def test_excluded_site_absent_from_report(self):
        result = ask("A fürdő kivételével novemberben ne az őrzést, "
                     "hanem az energiát vizsgáld minden telephelyen!")
        self.assertNotIn("fürdő", result["report_hu"].lower())
        self.assertNotIn("2 400 000", result["report_hu"])

    def test_include_only_named_site(self):
        result = ask("Csak a kemping energiáját vizsgáld novemberben!")
        self.assertNotIn("fürdő", result["report_hu"].lower())
        self.assertIn("Kemping", result["report_hu"])

    def test_metric_without_data_asks_instead_of_false_calm(self):
        result = ask("Vizsgáld az őrzést novemberben!")
        self.assertEqual(result["status"], "clarification")
        self.assertIn("nincs betöltött adat", result["question_hu"])

    def test_period_bounds_findings(self):
        result = ask("Vizsgáld az energiát szeptemberben!")
        self.assertNotIn("2 400 000", result["report_hu"])


class TestLanguageHardening(unittest.TestCase):
    def setUp(self):
        self.tenant = load("tenant_nyirbator.json")

    def test_nem_hanem_negation(self):
        spec = parse_hu("Nem az őrzést vizsgáld, hanem az energiát "
                        "novemberben!", self.tenant, year=2026)
        self.assertEqual(spec["focus_metrics"], ["energia"])
        self.assertEqual(spec["exclude_metrics"], ["őrzés"])

    def test_compound_word_is_one_metric(self):
        spec = parse_hu("Vizsgáld az energiaköltséget novemberben!",
                        self.tenant, year=2026)
        self.assertEqual(spec["focus_metrics"], ["energia"])

    def test_hibatlan_is_not_karbantartas(self):
        spec = parse_hu("Vizsgáld a hibátlan működést és az energiát "
                        "novemberben!", self.tenant, year=2026)
        self.assertEqual(spec["focus_metrics"], ["energia"])

    def test_invalid_month_asks(self):
        with self.assertRaises(ClarificationNeeded):
            parse_hu("Vizsgáld az energiát 2026-13 hónapban!",
                     self.tenant, year=2026)

    def test_month_range_kept(self):
        spec = parse_hu("Vizsgáld az energiát novembertől decemberig!",
                        self.tenant, year=2026)
        self.assertEqual(spec["period"], {"from": "2026-11", "to": "2026-12"})


class TestDataEngineerHardening(unittest.TestCase):
    def test_invalid_month_and_nan_quarantined(self):
        data = ("Telephely;Időszak;Mutató;Érték;Mértékegység\n"
                "kemping;2026-13;energia;100;ezer Ft\n"
                "kemping;2026-11;energia;nan;ezer Ft\n"
                "kemping;2026-10;energia;inf;ezer Ft\n").encode("utf-8")
        result = import_csv("x.csv", data)
        self.assertEqual(result.records, [])
        self.assertEqual(len(result.quarantine), 3)

    def test_ambiguous_number_quarantined_not_guessed(self):
        data = ("Telephely;Időszak;Mutató;Érték;Mértékegység\n"
                "kemping;2026-11;energia;1.234;ezer Ft\n").encode("utf-8")
        result = import_csv("x.csv", data)
        self.assertEqual(result.records, [])
        self.assertIn("kétértelmű", result.issue_list_hu[0])

    def test_cp1250_csv_decoded(self):
        text = ("Telephely;Időszak;Mutató;Érték;Mértékegység\n"
                "Művelődési ház;2026-11;energia;460;ezer Ft\n")
        result = import_csv("x.csv", text.encode("cp1250"))
        self.assertEqual(len(result.records), 1)
        self.assertIn("művelődési", result.records[0]["site"])

    def test_xlsx_sparse_cells_keep_columns(self):
        sheet = ('<?xml version="1.0"?>'
                 '<worksheet xmlns="http://schemas.openxmlformats.org/'
                 'spreadsheetml/2006/main"><sheetData>'
                 '<row r="1"><c r="A1" t="inlineStr"><is><t>Telephely</t>'
                 '</is></c><c r="B1" t="inlineStr"><is><t>Időszak</t></is>'
                 '</c><c r="C1" t="inlineStr"><is><t>Mutató</t></is></c>'
                 '<c r="D1" t="inlineStr"><is><t>Érték</t></is></c>'
                 '<c r="E1" t="inlineStr"><is><t>Mértékegység</t></is></c>'
                 '</row>'
                 # Mutató cell omitted (empty): value must stay in column D
                 '<row r="2"><c r="A2" t="inlineStr"><is><t>kemping</t>'
                 '</is></c><c r="B2" t="inlineStr"><is><t>2026-11</t></is>'
                 '</c><c r="D2"><v>320</v></c>'
                 '<c r="E2" t="inlineStr"><is><t>ezer Ft</t></is></c>'
                 '</row></sheetData></worksheet>')
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as archive:
            archive.writestr("xl/worksheets/sheet1.xml", sheet)
        result = import_xlsx("x.xlsx", buf.getvalue())
        self.assertEqual(len(result.records), 1)
        self.assertEqual(result.records[0]["value"], 320_000)

    def test_corrupt_xlsx_quarantined_not_crash(self):
        result = import_xlsx("x.xlsx", b"not a zip")
        self.assertEqual(result.records, [])
        self.assertIn("nem olvasható", result.issue_list_hu[0])


class TestApprovalSafety(unittest.TestCase):
    def build(self):
        engine = TaskEngine()
        self.calls = []
        engine.register(
            {"schema_version": 1, "name": "close_incident",
             "version": "0.1.0", "requires": [], "provides": ["closed"],
             "permission": "write", "mutates": True},
            lambda ctx, actor: self.calls.append(actor) or {"closed": True})
        return engine

    def test_forged_approval_rejected(self):
        engine = self.build()
        with self.assertRaises(ClarificationNeeded):
            engine.approve_and_execute(
                {"operation": "close_incident", "proposal_id": "forged"},
                {}, {"id": "x", "role": "intezmenyvezeto"})
        self.assertEqual(self.calls, [])

    def test_approval_single_use_and_context_bound(self):
        engine = self.build()
        actor = {"id": "boss", "role": "intezmenyvezeto"}
        staged = engine.execute("close_incident", {"incident": "inc-1"}, actor)
        with self.assertRaises(ClarificationNeeded):
            engine.approve_and_execute(
                staged["proposal"], {"incident": "inc-2"}, actor)
        done = engine.approve_and_execute(
            staged["proposal"], {"incident": "inc-1"}, actor)
        self.assertTrue(done["context"]["closed"])
        with self.assertRaises(ClarificationNeeded):
            engine.approve_and_execute(
                staged["proposal"], {"incident": "inc-1"}, actor)
        self.assertEqual(len(self.calls), 1)

    def test_read_only_actor_cannot_approve(self):
        engine = self.build()
        actor = {"id": "boss", "role": "intezmenyvezeto"}
        staged = engine.execute("close_incident", {}, actor)
        with self.assertRaises(ClarificationNeeded):
            engine.approve_and_execute(
                staged["proposal"], {},
                {"id": "reader", "role": "intezmenyvezeto",
                 "permission": "read"})
        self.assertEqual(self.calls, [])


class TestKernelHardening(unittest.TestCase):
    def setUp(self):
        self.kernel = Kernel(load("model_nyirbator.json"))
        self.boss = {"id": "b", "role": "intezmenyvezeto"}

    def test_unknown_role_cannot_create(self):
        with self.assertRaises(Rejected):
            self.kernel.create_object({"id": "x", "role": "hacker"},
                                      "inc-1", "Incident", "reported")

    def test_required_field_zero_is_a_value(self):
        self.kernel.create_object(self.boss, "inc-1", "Incident", "reported")
        result = self.kernel.apply(self.boss, "assign_incident", "inc-1",
                                   {"assignee": 0})
        self.assertEqual(result["state"], "assigned")

    def test_invalid_coordinates_rejected(self):
        with self.assertRaises(Rejected):
            self.kernel.create_object(self.boss, "site-1", "Site", "active",
                                      {"lat": 999, "lon": 22.0})

    def test_duplicate_link_is_idempotent(self):
        self.kernel.create_object(self.boss, "site-1", "Site", "active")
        self.kernel.create_object(self.boss, "inc-1", "Incident", "reported")
        self.kernel.link(self.boss, "inc-1", "reported_at", "site-1")
        events_before = len(self.kernel.events())
        self.kernel.link(self.boss, "inc-1", "reported_at", "site-1")
        self.assertEqual(len(self.kernel.events()), events_before)
        self.assertTrue(self.kernel.verify_chain())


class TestRelativePeriods(unittest.TestCase):
    """Seed-eval regressions: relative Hungarian periods must never
    silently resolve to the wrong year."""

    def setUp(self):
        self.tenant = load("tenant_nyirbator.json")

    def test_last_year_month_is_not_this_year(self):
        spec = parse_hu("Mennyi volt tavaly novemberben a fürdő energiája?",
                        self.tenant, year=2026)
        self.assertEqual(spec["period"],
                         {"from": "2025-11", "to": "2025-11"})

    def test_last_year_accentless(self):
        spec = parse_hu("Tavaly novemberben mennyi volt az energia?",
                        self.tenant, year=2026)
        self.assertEqual(spec["period"]["from"], "2025-11")

    def test_last_year_december_to_this_year_january(self):
        spec = parse_hu(
            "Tavaly decembertől idén januárig hogyan alakult az energia?",
            self.tenant, year=2026)
        self.assertEqual(spec["period"],
                         {"from": "2025-12", "to": "2026-01"})

    def test_last_month_relative_to_today(self):
        from datetime import date
        spec = parse_hu("Az elmúlt hónapban hol ugrott meg az energiaköltség?",
                        self.tenant, today=date(2026, 12, 12))
        self.assertEqual(spec["period"],
                         {"from": "2026-11", "to": "2026-11"})
        spec = parse_hu("Múlt hónapban mennyi volt a bevétel?",
                        self.tenant, today=date(2026, 1, 15))
        self.assertEqual(spec["period"],
                         {"from": "2025-12", "to": "2025-12"})

    def test_last_year_alone_is_full_previous_year(self):
        spec = parse_hu("Tavaly mennyi volt az energiaköltség?",
                        self.tenant, year=2026)
        self.assertEqual(spec["period"],
                         {"from": "2025-01", "to": "2025-12"})

    def test_simulation_percent_is_kept_with_sign(self):
        spec = parse_hu(
            "Mi lenne, ha 10 százalékkal csökkentenénk az "
            "energiaköltséget novemberben?", self.tenant, year=2026)
        self.assertEqual(spec["intent"], "simulate")
        self.assertEqual(spec["parameters"], {"change_percent": -10})


if __name__ == "__main__":
    unittest.main()
