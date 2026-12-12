"""Data Engineer quality layer: duplicates, contradictions, units.

Nothing is silently fixed. Exact duplicates are reported, conflicting
values for the same site/period/metric are contradictions requiring a
human decision, and unit mixing inside one series is flagged before
any analysis can produce confident nonsense.
"""
from __future__ import annotations

from collections import defaultdict


def quality_report(records: list[dict]) -> dict:
    by_key: dict[tuple, list[dict]] = defaultdict(list)
    units_by_series: dict[tuple, set] = defaultdict(set)
    for record in records:
        key = (record["site"], record["period"], record["metric"])
        by_key[key].append(record)
        units_by_series[(record["site"], record["metric"])].add(
            record.get("unit"))

    duplicates, contradictions = [], []
    for (site, period, metric), rows in sorted(by_key.items()):
        if len(rows) < 2:
            continue
        values = {row["value"] for row in rows}
        entry = {"site": site, "period": period, "metric": metric,
                 "rows": [row["lineage"] for row in rows],
                 "values": sorted(values)}
        if len(values) == 1:
            duplicates.append(entry)
        else:
            contradictions.append(entry)

    unit_conflicts = [
        {"site": site, "metric": metric, "units": sorted(str(u) for u in units)}
        for (site, metric), units in sorted(units_by_series.items())
        if len(units) > 1
    ]
    negatives = [
        {"site": r["site"], "period": r["period"], "metric": r["metric"],
         "value": r["value"], "lineage": r["lineage"]}
        for r in records if r["value"] < 0
    ]
    return {
        "records": len(records),
        "duplicates": duplicates,
        "contradictions": contradictions,
        "unit_conflicts": unit_conflicts,
        "negatives": negatives,
        "clean": not (contradictions or unit_conflicts),
    }


def quality_summary_hu(report: dict) -> list[str]:
    lines = []
    if report["duplicates"]:
        lines.append(
            f"{len(report['duplicates'])} pontos duplikátum található; "
            "egyszer számoljuk, de jelezzük.")
    for item in report["contradictions"]:
        lines.append(
            f"Ellentmondás: {item['site']}, {item['period']}, "
            f"{item['metric']} több értékkel szerepel "
            f"({', '.join(str(v) for v in item['values'])}). "
            "Emberi döntés kell, nem választunk csendben.")
    for item in report["unit_conflicts"]:
        lines.append(
            f"Mértékegység-keveredés: {item['site']}, {item['metric']} "
            f"({', '.join(item['units'])}). Az elemzés egységenként külön fut.")
    if report["negatives"]:
        lines.append(
            f"{len(report['negatives'])} negatív érték található; "
            "ellenőrizd, jóváírásról vagy hibáról van-e szó.")
    if not lines:
        lines.append("Adatminőség: nincs duplikátum, ellentmondás vagy "
                     "mértékegység-keveredés.")
    return lines
