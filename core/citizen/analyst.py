"""Deterministic Business Analyst: anomalies, SLA reconciliation, simulation.

No LLM, no guessing: every number is computed from loaded records and
carries lineage back to source rows.
"""
from __future__ import annotations

import statistics
from collections import defaultdict

from .stats_engine import detect_anomalies, monte_carlo_budget


def series_by_site(records: list[dict], metric: str) -> dict[tuple, list[dict]]:
    """Group by (site, unit): comparing kWh against HUF in one series
    would produce confident nonsense, so units never mix."""
    grouped = defaultdict(list)
    for record in records:
        if record["metric"] == metric:
            grouped[(record["site"], record.get("unit"))].append(record)
    for key in grouped:
        grouped[key].sort(key=lambda r: r["period"])
    return dict(grouped)


def anomalies(records: list[dict], metric: str, threshold: float = 0.3) -> list[dict]:
    """Robust anomaly detection: modified z-score (median/MAD) when the
    series is long enough, median-deviation fallback for short series.
    Every finding carries method, evidence and lineage."""
    findings = []
    for (site, unit), series in series_by_site(records, metric).items():
        if len(series) < 3:
            continue
        median = statistics.median(r["value"] for r in series)
        if median == 0:
            continue
        robust = {}
        if len(series) >= 4:
            for hit in detect_anomalies(
                    [(r["period"], r["value"]) for r in series]):
                robust[hit["period"]] = hit
        for record in series:
            deviation = (record["value"] - median) / abs(median)
            hit = robust.get(record["period"])
            if hit is not None or abs(deviation) >= threshold:
                findings.append({
                    "site": site, "period": record["period"], "metric": metric,
                    "unit": unit,
                    "value": record["value"], "median": median,
                    "deviation_ratio": round(deviation, 4),
                    "modified_z": hit["modified_z"] if hit else None,
                    "method": hit["method"] if hit else "median_deviation",
                    "lineage": record["lineage"]})
    return sorted(findings, key=lambda f: -abs(f["deviation_ratio"]))


def missing_periods(records: list[dict], metric: str,
                    expected: list[str]) -> list[dict]:
    findings = []
    seen = set()
    for (site, _unit), series in series_by_site(records, metric).items():
        present = {r["period"] for r in series}
        own_range = [p for p in expected
                     if min(present) <= p] if present else []
        for period in own_range:
            if period not in present and (site, period) not in seen:
                seen.add((site, period))
                findings.append({"site": site, "period": period, "metric": metric})
    return findings


def sla_reconciliation(contracted: dict[str, float],
                       delivered: dict[str, float]) -> list[dict]:
    """Compare contracted vs delivered (e.g. guarding minutes per site)."""
    rows = []
    for site in sorted(set(contracted) | set(delivered)):
        want, got = contracted.get(site, 0.0), delivered.get(site, 0.0)
        rows.append({
            "site": site, "contracted": want, "delivered": got,
            "difference": got - want,
            "fulfillment_ratio": round(got / want, 4) if want else None,
            "breach": bool(want and got < want)})
    return rows


def simulate_budget(records: list[dict], metric: str,
                    change_ratio: float) -> list[dict]:
    """Counterfactual: what if this metric changes by change_ratio per site?"""
    totals = defaultdict(float)
    for record in records:
        if record["metric"] == metric:
            totals[(record["site"], record.get("unit"))] += record["value"]
    rows = []
    for (site, unit), total in sorted(totals.items(), key=lambda kv: str(kv[0])):
        mc = monte_carlo_budget(total, change_ratio * 100)
        rows.append({"site": site, "unit": unit, "current": total,
                     "simulated": round(total * (1 + change_ratio), 2),
                     "difference": round(total * change_ratio, 2),
                     "p10": mc["p10"], "p50": mc["p50"], "p90": mc["p90"],
                     "method": mc["method"]})
    return rows
    return [{"site": site, "unit": unit, "current": total,
             "simulated": round(total * (1 + change_ratio), 2),
             "difference": round(total * change_ratio, 2)}
            for (site, unit), total in sorted(totals.items(),
                                               key=lambda kv: str(kv[0]))]
