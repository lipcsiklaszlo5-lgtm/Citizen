"""End-to-end demo wiring: Hungarian sentence -> TaskSpec -> analysis -> report.

This is the pipeline from the master specification, with demo records.
Real deployments load records through the Data Engineer instead.

Site identity is resolved through the tenant (id, name and aliases all
map to the site id) before any filtering, so an excluded site can never
slip back into the report under its display name. The requested period
bounds the findings; earlier records are history for the median, and a
metric with no loaded data is a clarification, never a false
"no anomaly" report.
"""
from __future__ import annotations

import json
import unicodedata
from pathlib import Path

from .analyst import anomalies, missing_periods, simulate_budget
from .prediction import prediction_lines_hu, predictions
from .causal import nyirbator_graph, propagation_lines_hu
from .scenario import decision_lines_hu
from .data_engineer import import_csv
from .language import parse_hu
from .report import energy_report_hu
from .task_engine import ClarificationNeeded

DEMO_CSV = """Telephely;Időszak;Mutató;Érték;Mértékegység
sárkány fürdő;2026-04;energia;1180;ezer Ft
sárkány fürdő;2026-05;energia;1210;ezer Ft
sárkány fürdő;2026-06;energia;1195;ezer Ft
sárkány fürdő;2026-07;energia;1220;ezer Ft
sárkány fürdő;2026-08;energia;1205;ezer Ft
sárkány fürdő;2026-09;energia;1200;ezer Ft
sárkány fürdő;2026-10;energia;1250;ezer Ft
sárkány fürdő;2026-11;energia;2400;ezer Ft
kemping;2026-09;energia;300;ezer Ft
kemping;2026-11;energia;320;ezer Ft
művelődési ház;2026-09;energia;450;ezer Ft
művelődési ház;2026-10;energia;470;ezer Ft
művelődési ház;2026-11;energia;460;ezer Ft
""".encode("utf-8")

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def load_tenant(name: str = "tenant_nyirbator.json") -> dict:
    return json.loads((EXAMPLES / name).read_text(encoding="utf-8"))


def _fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", str(text).lower())
                   if not unicodedata.combining(c)).strip()


def _site_resolver(tenant: dict) -> tuple[dict, dict]:
    """Map every known spelling of a site to its id; id -> display name."""
    by_spelling, display = {}, {}
    for site in tenant.get("sites", []):
        display[site["id"]] = site["name"]
        for spelling in [site["id"], site["name"]] + site.get("aliases", []):
            by_spelling[_fold(spelling)] = site["id"]
    return by_spelling, display


def _months_between(start: str, end: str) -> list[str]:
    year, month = int(start[:4]), int(start[5:7])
    months = []
    while f"{year}-{month:02d}" <= end:
        months.append(f"{year}-{month:02d}")
        month += 1
        if month > 12:
            year, month = year + 1, 1
    return months


def ask(sentence: str, tenant: dict | None = None,
        stored_records: list[dict] | None = None,
        llm_provider=None) -> dict:
    tenant = tenant or load_tenant()
    # Gemini interprets first when configured; the deterministic core
    # validates, calculates and reports. A Gemini proposal must pass
    # the deterministic guardrail whenever the deterministic parser
    # understood the sentence; on any provider failure the
    # deterministic path stands.
    if llm_provider is None:
        from .gemini_adapter import GeminiProvider
        llm_provider = GeminiProvider.from_env()
    deterministic_spec = None
    deterministic_error = None
    try:
        deterministic_spec = parse_hu(sentence, tenant)
    except ClarificationNeeded as error:
        deterministic_error = error
    spec = None
    if llm_provider is not None:
        try:
            proposal = llm_provider.propose_taskspec(sentence, tenant)
            if deterministic_spec is not None:
                from .language import guardrail_llm_proposal
                spec = guardrail_llm_proposal(proposal, deterministic_spec)
            else:
                spec = proposal
        except ClarificationNeeded as llm_error:
            if deterministic_spec is None:
                return {"status": "clarification",
                        "question_hu": llm_error.question_hu}
        except Exception:
            spec = None
    if spec is None:
        if deterministic_spec is not None:
            spec = deterministic_spec
        else:
            return {"status": "clarification",
                    "question_hu": deterministic_error.question_hu}
    # Tenant isolation: a proposal may never reference sites outside
    # this tenant, whatever the language model hallucinated.
    valid_sites = {site["id"] for site in tenant.get("sites", [])}
    spec["include_sites"] = [s for s in spec.get("include_sites", [])
                             if s in valid_sites]
    spec["exclude_sites"] = [s for s in spec.get("exclude_sites", [])
                             if s in valid_sites]
    if len(spec["focus_metrics"]) > 1:
        return {"status": "clarification",
                "question_hu": "Egyszerre egy mutatót tudok bizonyítottan "
                               "vizsgálni. Melyiket nézzem először: "
                               + ", ".join(spec["focus_metrics"]) + "?"}
    if not spec["focus_metrics"]:
        if spec["intent"] == "simulate":
            spec["focus_metrics"] = ["energia"]
        else:
            return {"status": "clarification",
                    "question_hu": "Melyik mutatót vizsgáljam: energiát, "
                                   "őrzést, karbantartást, költséget vagy "
                                   "bevételt?"}
    metric = spec["focus_metrics"][0]
    period_from, period_to = spec["period"]["from"], spec["period"]["to"]

    if stored_records:
        imported_records, quarantine = stored_records, []
    else:
        imported = import_csv("demo-energia.csv", DEMO_CSV)
        imported_records, quarantine = imported.records, imported.issue_list_hu
    by_spelling, display = _site_resolver(tenant)
    records = []
    for record in imported_records:
        folded = _fold(record["site"])
        site_id = by_spelling.get(folded)
        if site_id is None:
            # Real exports name sites loosely ("sarkany furdo" for the
            # tenant's "furdo" alias). Accept a token-subset match only
            # when exactly one site matches; ambiguity stays unresolved
            # and visible instead of being guessed.
            tokens = set(folded.split())
            candidates = {sid for spelling, sid in by_spelling.items()
                          if set(spelling.split()) <= tokens
                          or tokens <= set(spelling.split())}
            site_id = candidates.pop() if len(candidates) == 1 else record["site"]
        records.append(record | {"site": site_id})
    if spec.get("include_sites"):
        records = [r for r in records if r["site"] in spec["include_sites"]]
    if spec.get("exclude_sites"):
        records = [r for r in records if r["site"] not in spec["exclude_sites"]]

    metric_records = [r for r in records if r["metric"] == metric]
    if not metric_records:
        return {"status": "clarification",
                "question_hu": f"A(z) {metric} mutatóhoz nincs betöltött adat "
                               "a kiválasztott telephelyeken. Töltsünk be "
                               "adatot, vagy másik mutatót vizsgáljak?"}

    history = [r for r in metric_records if r["period"] <= period_to]
    found = [f for f in anomalies(history, metric)
             if period_from <= f["period"] <= period_to]
    earliest = min(r["period"] for r in metric_records)
    expected = _months_between(earliest, period_to)
    missing = missing_periods(history, metric, expected)
    simulation = simulate_budget(
        [r for r in metric_records if period_from <= r["period"] <= period_to],
        metric, spec.get("parameters", {}).get("change_percent", -10)
        / 100) if spec["intent"] == "simulate" else None

    def named(rows):
        return [row | {"site": display.get(row["site"], row["site"])}
                for row in rows]

    report = energy_report_hu(tenant["name"], period_from,
                              named(found), named(missing),
                              named(simulation) if simulation else None)
    forecast_items = predictions(history, metric)
    if forecast_items:
        lines = report.split("\n")
        footer = lines[-2:]
        decision = []
        riskiest = max(forecast_items,
                       key=lambda i: i["breach_probability"])
        if metric in ("energia", "őrzés"):
            decision = decision_lines_hu(
                riskiest["point"], metric,
                display.get(riskiest["site"], riskiest["site"]))
        causal = []
        if metric == "energia" and found:
            shock = max(found, key=lambda a: abs(a["deviation_ratio"]))
            causal = propagation_lines_hu(nyirbator_graph().propagate(
                {"furdo_energia": round(shock["deviation_ratio"] * 100, 1)}))
        report = "\n".join(lines[:-2]
                            + prediction_lines_hu(forecast_items, display)
                            + decision + causal + footer)
    return {"status": "done", "taskspec": spec, "report_hu": report,
            "quarantine_hu": quarantine}
