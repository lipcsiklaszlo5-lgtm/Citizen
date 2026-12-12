"""Deterministic mathematical analyst core.

Robust statistics only: median/MAD anomaly detection, Theil-Sen
trend, seasonal decomposition, forecast with prediction interval,
seeded Monte Carlo budget simulation, price/volume variance
decomposition and Spearman correlation. Every result carries its
method and inputs so a report can cite the evidence. No randomness
without a fixed seed; same input, same output, always.
"""
from __future__ import annotations

import math
import random
import statistics


def median(values: list[float]) -> float:
    return statistics.median(values)


def mad(values: list[float]) -> float:
    """Median absolute deviation, the robust spread measure."""
    centre = median(values)
    return median([abs(v - centre) for v in values])


def modified_z_scores(values: list[float]) -> list[float]:
    """Iglewicz-Hoaglin modified z-score; |z| > 3.5 marks an outlier."""
    centre = median(values)
    spread = mad(values)
    if spread == 0:
        return [0.0 if v == centre else math.inf for v in values]
    return [0.6745 * (v - centre) / spread for v in values]


def detect_anomalies(series: list[tuple[str, float]],
                     threshold: float = 3.5) -> list[dict]:
    """series: [(period, value)] -> anomalies with evidence."""
    values = [v for _, v in series]
    if len(values) < 4:
        return []
    scores = modified_z_scores(values)
    centre, spread = median(values), mad(values)
    return [
        {"period": period, "value": value, "modified_z": round(z, 3),
         "median": centre, "mad": spread,
         "deviation_percent": round((value - centre) / centre * 100, 2)
         if centre else None,
         "method": "modified_z_mad"}
        for (period, value), z in zip(series, scores)
        if abs(z) > threshold
    ]


def theil_sen_slope(values: list[float]) -> float:
    """Median of pairwise slopes: robust trend per step."""
    slopes = []
    for i in range(len(values)):
        for j in range(i + 1, len(values)):
            slopes.append((values[j] - values[i]) / (j - i))
    return median(slopes) if slopes else 0.0


def seasonal_indices(monthly: list[tuple[int, float]]) -> dict[int, float]:
    """monthly: [(month 1-12, value)] -> index per month (1.0 = average)."""
    overall = median([v for _, v in monthly])
    if not overall:
        return {}
    by_month: dict[int, list[float]] = {}
    for month, value in monthly:
        by_month.setdefault(month, []).append(value)
    return {month: round(median(vals) / overall, 4)
            for month, vals in sorted(by_month.items())}


def forecast_next(values: list[float], steps: int = 1) -> list[dict]:
    """Theil-Sen trend forecast with MAD-based prediction interval."""
    if len(values) < 3:
        raise ValueError("legalább 3 adatpont kell az előrejelzéshez")
    slope = theil_sen_slope(values)
    intercept = median([v - slope * i for i, v in enumerate(values)])
    residuals = [v - (intercept + slope * i) for i, v in enumerate(values)]
    sigma = 1.4826 * mad(residuals)  # MAD -> consistent sigma estimate
    result = []
    for step in range(1, steps + 1):
        index = len(values) - 1 + step
        point = intercept + slope * index
        margin = 1.96 * sigma * math.sqrt(step)
        result.append({
            "step": step, "point": round(point, 2),
            "low": round(point - margin, 2),
            "high": round(point + margin, 2),
            "slope_per_step": round(slope, 4),
            "method": "theil_sen_mad_interval",
        })
    return result


def monte_carlo_budget(base: float, change_percent: float,
                       volatility_percent: float = 5.0,
                       runs: int = 10000, seed: int = 42) -> dict:
    """Seeded, reproducible budget simulation with percentiles."""
    rng = random.Random(seed)
    target = base * (1 + change_percent / 100)
    outcomes = sorted(
        rng.gauss(target, abs(target) * volatility_percent / 100)
        for _ in range(runs))

    def percentile(p: float) -> float:
        index = min(runs - 1, max(0, int(p / 100 * runs)))
        return round(outcomes[index], 2)

    return {
        "base": base, "change_percent": change_percent,
        "expected": round(target, 2),
        "p10": percentile(10), "p50": percentile(50), "p90": percentile(90),
        "runs": runs, "seed": seed, "method": "monte_carlo_gauss_seeded",
    }


def variance_decomposition(plan_price: float, plan_qty: float,
                           actual_price: float, actual_qty: float) -> dict:
    """Split cost variance into price and volume effects, exactly."""
    plan = plan_price * plan_qty
    actual = actual_price * actual_qty
    price_effect = (actual_price - plan_price) * actual_qty
    volume_effect = (actual_qty - plan_qty) * plan_price
    return {
        "plan": round(plan, 2), "actual": round(actual, 2),
        "total_variance": round(actual - plan, 2),
        "price_effect": round(price_effect, 2),
        "volume_effect": round(volume_effect, 2),
        "check": round(price_effect + volume_effect - (actual - plan), 6),
        "method": "price_volume_decomposition",
    }


def spearman(xs: list[float], ys: list[float]) -> float:
    """Rank correlation in [-1, 1]; robust to outliers."""
    if len(xs) != len(ys) or len(xs) < 3:
        raise ValueError("azonos hosszúságú, legalább 3 elemű sorok kellenek")

    def ranks(values: list[float]) -> list[float]:
        order = sorted(range(len(values)), key=lambda i: values[i])
        result = [0.0] * len(values)
        for rank, index in enumerate(order, start=1):
            result[index] = rank
        return result

    rx, ry = ranks(xs), ranks(ys)
    mx, my = statistics.mean(rx), statistics.mean(ry)
    numerator = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    denominator = math.sqrt(
        sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry))
    return round(numerator / denominator, 4) if denominator else 0.0
