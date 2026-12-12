"""Auto-predicting dashboard payload for the canvas.

The canvas predicts on its own: series, forecast with band, anomaly
state, breach probability and ranked decision bundles, computed
deterministically from whatever records are loaded.
"""
from __future__ import annotations

from collections import defaultdict

from .analyst import anomalies, missing_periods
from .automations import evaluate
from .prediction import predictions
from .scenario import rank_interventions
from .site_state import site_states


def dashboard_payload(tenant: dict, records: list[dict],
                      metric: str | None = None) -> dict:
    if metric is None:
        from collections import Counter
        counts = Counter(r["metric"] for r in records)
        metric = counts.most_common(1)[0][0] if counts else "energia"
    display = {s["id"]: s["name"] for s in tenant.get("sites", [])}
    series: dict[str, list[dict]] = defaultdict(list)
    for record in records:
        if record["metric"] == metric:
            series[record["site"]].append(
                {"period": record["period"], "value": record["value"]})
    for rows in series.values():
        rows.sort(key=lambda r: r["period"])
    forecast = predictions(records, metric)
    for item in forecast:
        item["site_name"] = display.get(item["site"], item["site"])
    found = anomalies(records, metric)
    decisions = []
    if forecast:
        riskiest = max(forecast, key=lambda i: i["breach_probability"])
        if metric in ("energia", "őrzés"):
            decisions = rank_interventions(riskiest["point"], metric)[:3]
    states = site_states(tenant, records)
    periods = sorted({r["period"] for r in records if r["metric"] == metric})
    missing = missing_periods(records, metric, periods) if periods else []
    alerts = evaluate(
        [{"site": display.get(a["site"], a["site"]), "period": a["period"],
          "modified_z": a.get("modified_z")} for a in found],
        forecast,
        [{"site": display.get(m["site"], m["site"]), "period": m["period"]}
         for m in missing])
    total_latest = 0.0
    for rows in series.values():
        if rows:
            total_latest += rows[-1]["value"]
    return {
        "metric": metric,
        "series": {display.get(site, site): rows
                   for site, rows in series.items()},
        "predictions": forecast,
        "anomalies": [{"site": display.get(a["site"], a["site"]),
                       "period": a["period"], "value": a["value"],
                       "modified_z": a.get("modified_z")} for a in found],
        "decisions": decisions,
        "alerts": alerts,
        "site_states": {display.get(site, site): state
                        for site, state in states.items()},
        "kpi": {"total_latest": total_latest,
                "anomaly_count": len(found),
                "site_count": len(series),
                "max_breach_probability": max(
                    (p["breach_probability"] for p in forecast),
                    default=0)},
    }
