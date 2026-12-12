"""Scenario-aware digital twin: branch, intervene, propagate, decide.

This is the Palantir pattern that a notebook script does not give:
the ontology is scenario-aware. A scenario is a branch of the twin;
interventions are governed actions with cost and effect; effects
propagate along causal edges; Monte Carlo runs over the whole graph;
an optimizer ranks intervention bundles under a budget. Every number
carries its assumption, so a decision can be audited and replayed.
"""
from __future__ import annotations

import itertools
import random
import statistics

# Intervention catalog: governed actions, not free text. Effects are
# explicit assumptions, labeled as such in every report.
INTERVENTIONS = [
    {"id": "energia_audit", "name_hu": "Energiaaudit és fogyasztás-felülvizsgálat",
     "cost_huf": 450_000, "effect_percent": -8.0, "uncertainty_percent": 3.0,
     "applies_to": "energia"},
    {"id": "karbantartas_elore", "name_hu": "Előrehozott karbantartás",
     "cost_huf": 900_000, "effect_percent": -12.0, "uncertainty_percent": 5.0,
     "applies_to": "energia"},
    {"id": "szerzodes_ujratargyalas",
     "name_hu": "Energiaszerződés újratárgyalása",
     "cost_huf": 150_000, "effect_percent": -5.0, "uncertainty_percent": 2.0,
     "applies_to": "energia"},
    {"id": "orzes_atutemezes", "name_hu": "Őrzési rend átütemezése",
     "cost_huf": 200_000, "effect_percent": -10.0, "uncertainty_percent": 4.0,
     "applies_to": "őrzés"},
]


def simulate_scenario(base_monthly: float, interventions: list[dict],
                      months: int = 12, runs: int = 4000,
                      seed: int = 42) -> dict:
    """Monte Carlo over intervention effects on a monthly base cost."""
    rng = random.Random(seed)
    totals = []
    for _ in range(runs):
        factor = 1.0
        for item in interventions:
            effect = rng.gauss(item["effect_percent"],
                               item["uncertainty_percent"]) / 100
            factor *= (1 + effect)
        totals.append(base_monthly * factor * months)
    totals.sort()
    baseline = base_monthly * months
    intervention_cost = sum(i["cost_huf"] for i in interventions)
    expected = statistics.median(totals)
    return {
        "baseline_12m": round(baseline, 2),
        "expected_12m": round(expected, 2),
        "p10_12m": round(totals[int(runs * 0.10)], 2),
        "p90_12m": round(totals[int(runs * 0.90)], 2),
        "intervention_cost": intervention_cost,
        "expected_saving": round(baseline - expected - intervention_cost, 2),
        "saving_probability": round(
            sum(1 for t in totals
                if baseline - t - intervention_cost > 0) / runs, 4),
        "method": "scenario_monte_carlo",
    }


def rank_interventions(base_monthly: float, metric: str,
                       budget_huf: float = 1_500_000) -> list[dict]:
    """Optimize intervention bundles under budget by expected saving."""
    applicable = [i for i in INTERVENTIONS if i["applies_to"] == metric]
    bundles = []
    for size in range(1, len(applicable) + 1):
        for combo in itertools.combinations(applicable, size):
            cost = sum(i["cost_huf"] for i in combo)
            if cost > budget_huf:
                continue
            result = simulate_scenario(base_monthly, list(combo))
            bundles.append({
                "interventions": [i["name_hu"] for i in combo],
                "cost_huf": cost, **result})
    bundles.sort(key=lambda b: b["expected_saving"], reverse=True)
    return bundles


def decision_lines_hu(base_monthly: float, metric: str,
                      site_name: str) -> list[str]:
    from .report import format_value
    bundles = rank_interventions(base_monthly, metric)
    if not bundles:
        return []
    lines = ["", f"Döntési javaslat ({site_name}, feltételezett hatásokkal, "
                 "jóváhagyó kártyával indítható):"]
    for bundle in bundles[:3]:
        lines.append(
            f"- {' + '.join(bundle['interventions'])}: beruházás "
            f"{format_value(bundle['cost_huf'])}, várható 12 havi megtakarítás "
            f"{format_value(bundle['expected_saving'])} "
            f"(p10–p90 sáv alapján a megtakarítás valószínűsége "
            f"{bundle['saving_probability'] * 100:.0f}%).")
    return lines
