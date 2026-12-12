"""Event-driven automations with dedupe, cooldown and approval staging.

Rules watch deterministic evidence: anomalies, breach probability,
missing data, arrears growth. A fired rule creates an alert and a
staged task proposal; nothing mutates without human approval. The
same rule for the same site and period never fires twice inside its
cooldown window, so leaders are not spammed by a persistent state.
"""
from __future__ import annotations

import sqlite3
import time

RULES = [
    {"id": "anomalia_riasztas", "name_hu": "Anomália riasztás",
     "cooldown_hours": 24, "severity": "magas"},
    {"id": "kuszob_kockazat", "name_hu": "Küszöb-átlépési kockázat",
     "cooldown_hours": 72, "severity": "közepes"},
    {"id": "hianyzo_adat", "name_hu": "Hiányzó adat figyelmeztetés",
     "cooldown_hours": 168, "severity": "közepes"},
    {"id": "kintlevoseg_novekedes", "name_hu": "Kintlévőség-növekedés",
     "cooldown_hours": 168, "severity": "magas"},
]


class AutomationStore:
    def __init__(self, db: sqlite3.Connection):
        self.db = db
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS automation_fired("
            "rule_id TEXT, dedupe_key TEXT, fired_at INTEGER, "
            "PRIMARY KEY(rule_id, dedupe_key))")
        self.db.commit()

    def should_fire(self, rule_id: str, dedupe_key: str,
                    cooldown_hours: int, now: int | None = None) -> bool:
        now = now or int(time.time())
        row = self.db.execute(
            "SELECT fired_at FROM automation_fired "
            "WHERE rule_id=? AND dedupe_key=?",
            (rule_id, dedupe_key)).fetchone()
        if row and now - row[0] < cooldown_hours * 3600:
            return False
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO automation_fired VALUES (?,?,?)",
                (rule_id, dedupe_key, now))
        return True


def evaluate(anomalies: list[dict], predictions: list[dict],
             missing: list[dict], store: AutomationStore | None = None,
             now: int | None = None) -> list[dict]:
    """Return alerts that pass dedupe/cooldown, each with a staged task."""
    rules = {rule["id"]: rule for rule in RULES}
    alerts = []

    def emit(rule_id, dedupe_key, title_hu, detail_hu, site):
        rule = rules[rule_id]
        if store is not None and not store.should_fire(
                rule_id, dedupe_key, rule["cooldown_hours"], now):
            return
        alerts.append({
            "rule_id": rule_id, "severity": rule["severity"],
            "title_hu": title_hu, "detail_hu": detail_hu, "site": site,
            "staged_task": {"site": site, "summary": title_hu,
                            "approval_required": True}})

    for item in anomalies:
        emit("anomalia_riasztas",
             f"{item['site']}:{item.get('period', '')}",
             f"Anomália: {item['site']}",
             f"Kiemelt eltérés {item.get('period', '')} időszakban, "
             f"módosított z-score: {item.get('modified_z')}.",
             item["site"])
    for item in predictions:
        if item["breach_probability"] >= 0.5:
            emit("kuszob_kockazat",
                 f"{item['site']}:{item['next_period']}",
                 f"Küszöb-kockázat: {item.get('site_name', item['site'])}",
                 f"A küszöb átlépésének valószínűsége "
                 f"{item['breach_probability'] * 100:.0f}% "
                 f"{item['next_period']} hónapra.",
                 item["site"])
    for item in missing:
        emit("hianyzo_adat", f"{item['site']}:{item['period']}",
             f"Hiányzó adat: {item['site']}",
             f"{item['period']} hónap adata hiányzik, az elemzés "
             "hiányos lehet.", item["site"])
    return alerts
