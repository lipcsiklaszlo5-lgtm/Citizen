"""Predictive layer: forecast, breach probability, early warning.

Deterministic and evidence-carrying. Theil-Sen trend + MAD residuals;
breach probability from the normal CDF over residual sigma. Same
input, same prediction, every number traceable to its series.
"""
from __future__ import annotations

import math
from collections import defaultdict

from .stats_engine import forecast_next, mad, median, theil_sen_slope


def _next_period(period: str) -> str:
    year, month = int(period[:4]), int(period[5:7])
    month += 1
    if month > 12:
        year, month = year + 1, 1
    return f"{year:04d}-{month:02d}"


def _normal_cdf(z: float) -> float:
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def predictions(records: list[dict], metric: str) -> list[dict]:
    series: dict[tuple, list[dict]] = defaultdict(list)
    for record in records:
        if record["metric"] == metric:
            series[(record["site"], record.get("unit", "HUF"))].append(record)
    results = []
    for (site, unit), rows in sorted(series.items()):
        rows = sorted(rows, key=lambda r: r["period"])
        if len(rows) < 4:
            continue
        values = [float(r["value"]) for r in rows]
        forecast = forecast_next(values, steps=1)[0]
        center = median(values)
        threshold = center * 1.2
        sigma = max(1.4826 * mad(values), abs(center) * 0.01, 1.0)
        breach = 1 - _normal_cdf((threshold - forecast["point"]) / sigma)
        slope = theil_sen_slope(values)
        trend_percent = slope / center * 100 if center else 0.0
        if breach >= 0.5:
            risk = "magas"
        elif breach >= 0.2:
            risk = "közepes"
        else:
            risk = "alacsony"
        results.append({
            "site": site, "unit": unit,
            "next_period": _next_period(rows[-1]["period"]),
            "point": round(forecast["point"], 2),
            "lower": round(forecast["low"], 2),
            "upper": round(forecast["high"], 2),
            "median": center, "threshold": round(threshold, 2),
            "breach_probability": round(breach, 4),
            "trend_percent_per_month": round(trend_percent, 2),
            "risk_hu": risk, "method": "theil_sen_mad_forecast",
            "based_on_periods": len(rows)})
    return results


def prediction_lines_hu(items: list[dict], site_names: dict) -> list[str]:
    from .report import format_value
    lines = ["", "Predikció és korai figyelmeztetés:"]
    for item in items:
        name = site_names.get(item["site"], item["site"])
        lines.append(
            f"- {name}: {item['next_period']} várható érték "
            f"{format_value(item['point'], item['unit'])} "
            f"(sáv: {format_value(item['lower'], item['unit'])} – "
            f"{format_value(item['upper'], item['unit'])}), "
            f"trend {item['trend_percent_per_month']:+.1f}%/hó, "
            f"a medián +20%-os küszöb átlépésének valószínűsége "
            f"{item['breach_probability'] * 100:.0f}% "
            f"({item['risk_hu']} kockázat, {item['based_on_periods']} "
            f"hónap alapján, módszer: {item['method']}).")
    return lines
