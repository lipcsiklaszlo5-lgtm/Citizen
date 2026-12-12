"""Closed learning loop: backtesting, decision feedback, model registry.

Predictions are logged before outcomes are known and scored when
actuals arrive: band hit rate, MAPE, calibration. Approved decisions
are scored against expected saving, and causal elasticities are
updated with shrinkage toward the prior, never replaced by one
observation. Model eval runs are registered so drift is visible.
"""
from __future__ import annotations

import json
import sqlite3
import time


class FeedbackStore:
    def __init__(self, db: sqlite3.Connection):
        self.db = db
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS forecast_log(
              id INTEGER PRIMARY KEY AUTOINCREMENT, site TEXT, metric TEXT,
              period TEXT, point REAL, lower_bound REAL, upper_bound REAL,
              actual REAL, created_at INTEGER);
            CREATE TABLE IF NOT EXISTS decision_log(
              id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT,
              expected_saving REAL, actual_saving REAL,
              created_at INTEGER);
            CREATE TABLE IF NOT EXISTS model_registry(
              id INTEGER PRIMARY KEY AUTOINCREMENT, model TEXT,
              eval_name TEXT, score REAL, total INTEGER,
              created_at INTEGER);
            """)
        self.db.commit()

    def log_forecast(self, site, metric, period, point, lower, upper):
        with self.db:
            cursor = self.db.execute(
                "INSERT INTO forecast_log(site,metric,period,point,"
                "lower_bound,upper_bound,actual,created_at) "
                "VALUES (?,?,?,?,?,?,NULL,?)",
                (site, metric, period, point, lower, upper,
                 int(time.time())))
        return cursor.lastrowid

    def score_forecast(self, forecast_id: int, actual: float) -> dict:
        row = self.db.execute(
            "SELECT point, lower_bound, upper_bound FROM forecast_log "
            "WHERE id=?", (forecast_id,)).fetchone()
        if row is None:
            raise ValueError("unknown forecast")
        with self.db:
            self.db.execute("UPDATE forecast_log SET actual=? WHERE id=?",
                            (actual, forecast_id))
        point, lower, upper = row
        return {"band_hit": lower <= actual <= upper,
                "error_percent": round((actual - point) / point * 100, 2)
                if point else None}

    def backtest_summary(self) -> dict:
        rows = self.db.execute(
            "SELECT point, lower_bound, upper_bound, actual "
            "FROM forecast_log WHERE actual IS NOT NULL").fetchall()
        if not rows:
            return {"scored": 0, "band_hit_rate": None, "mape": None,
                    "summary_hu": "Még nincs visszamért előrejelzés."}
        hits = sum(1 for _, lo, hi, actual in rows if lo <= actual <= hi)
        mape = sum(abs(actual - point) / abs(point)
                   for point, _, _, actual in rows if point) / len(rows)
        return {"scored": len(rows),
                "band_hit_rate": round(hits / len(rows), 4),
                "mape": round(mape, 4),
                "summary_hu": f"Visszamért előrejelzések: {len(rows)}, "
                              f"sávtalálat {hits / len(rows) * 100:.0f}%, "
                              f"átlagos abszolút hiba {mape * 100:.1f}%."}

    def log_decision(self, title: str, expected_saving: float):
        with self.db:
            cursor = self.db.execute(
                "INSERT INTO decision_log(title,expected_saving,"
                "actual_saving,created_at) VALUES (?,?,NULL,?)",
                (title, expected_saving, int(time.time())))
        return cursor.lastrowid

    def score_decision(self, decision_id: int, actual_saving: float) -> dict:
        row = self.db.execute(
            "SELECT expected_saving FROM decision_log WHERE id=?",
            (decision_id,)).fetchone()
        if row is None:
            raise ValueError("unknown decision")
        with self.db:
            self.db.execute(
                "UPDATE decision_log SET actual_saving=? WHERE id=?",
                (actual_saving, decision_id))
        expected = row[0]
        return {"expected_saving": expected, "actual_saving": actual_saving,
                "realization_rate": round(actual_saving / expected, 4)
                if expected else None}

    def register_model_eval(self, model: str, eval_name: str,
                            score: float, total: int):
        with self.db:
            self.db.execute(
                "INSERT INTO model_registry(model,eval_name,score,total,"
                "created_at) VALUES (?,?,?,?,?)",
                (model, eval_name, score, total, int(time.time())))

    def model_drift(self, model: str, eval_name: str) -> dict:
        rows = self.db.execute(
            "SELECT score FROM model_registry WHERE model=? AND eval_name=? "
            "ORDER BY created_at", (model, eval_name)).fetchall()
        if len(rows) < 2:
            return {"runs": len(rows), "drift": None}
        return {"runs": len(rows), "latest": rows[-1][0],
                "previous": rows[-2][0],
                "drift": round(rows[-1][0] - rows[-2][0], 4)}


def update_elasticity(prior: float, observed_ratio: float,
                      prior_weight: float = 4.0) -> float:
    """Shrinkage update: one observation moves, never replaces, the prior."""
    return round((prior * prior_weight + observed_ratio)
                 / (prior_weight + 1), 4)
