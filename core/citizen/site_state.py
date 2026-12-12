"""Site state for the digital twin map, derived from evidence.

Green: no anomaly, no open task. Yellow: missing data or moderate
deviation. Red: robust anomaly or open frontline task. The reason is
always stated in Hungarian; a colour without a reason is decoration.
"""
from __future__ import annotations

from .analyst import anomalies


def site_states(tenant: dict, records: list[dict],
                open_task_sites: set[str] | None = None) -> dict[str, dict]:
    open_task_sites = open_task_sites or set()
    metrics = {r["metric"] for r in records}
    found: dict[str, list[dict]] = {}
    for metric in metrics:
        for hit in anomalies(records, metric):
            found.setdefault(hit["site"], []).append(hit)
    states = {}
    for site in tenant.get("sites", []):
        site_id = site["id"]
        hits = found.get(site_id, [])
        strong = [h for h in hits
                  if h.get("modified_z") is not None
                  and abs(h["modified_z"]) > 3.5]
        if strong or site_id in open_task_sites:
            reasons = []
            if strong:
                reasons.append(
                    f"Anomália: {strong[0]['metric']} "
                    f"{strong[0]['deviation_ratio'] * 100:+.0f}% "
                    f"({strong[0]['period']})")
            if site_id in open_task_sites:
                reasons.append("Nyitott terepi feladat")
            states[site_id] = {"state": "red", "reason_hu": "; ".join(reasons)}
        elif hits:
            states[site_id] = {
                "state": "yellow",
                "reason_hu": f"Eltérés: {hits[0]['metric']} "
                             f"{hits[0]['deviation_ratio'] * 100:+.0f}% "
                             f"({hits[0]['period']})"}
        else:
            states[site_id] = {"state": "green",
                               "reason_hu": "Nincs kiemelt eltérés"}
    return states
