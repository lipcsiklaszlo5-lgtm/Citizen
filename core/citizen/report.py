"""Deterministic Hungarian Report Engine. Zero LLM text generation."""
from __future__ import annotations


def format_huf(value: float) -> str:
    return f"{value:,.0f} Ft".replace(",", " ")


_UNIT_LABELS = {"HUF": "Ft", "kWh": "kWh", "m3": "m³",
                "minute": "perc", "count": "db"}


def format_value(value: float, unit: str | None = "HUF") -> str:
    label = _UNIT_LABELS.get(unit, unit or "")
    text = f"{value:,.0f}".replace(",", " ")
    return f"{text} {label}".strip()


def energy_report_hu(tenant_name: str, period: str, anomalies: list[dict],
                     missing: list[dict], simulation: list[dict] | None = None) -> str:
    lines = [f"Vezetői jelentés – {tenant_name}, {period}", ""]
    if anomalies:
        lines.append("Kiemelt eltérések:")
        for item in anomalies:
            direction = "magasabb" if item["deviation_ratio"] > 0 else "alacsonyabb"
            percent = abs(item["deviation_ratio"]) * 100
            lines.append(
                f"- {item['site']}: {format_value(item['value'], item.get('unit'))}, "
                f"{percent:.0f}%-kal {direction} a telephely mediánjánál "
                f"({format_value(item['median'], item.get('unit'))})"
                + (f", módosított z-score: {item['modified_z']}"
                   if item.get("modified_z") is not None else "")
                + f". Módszer: {item.get('method', 'median_deviation')}. "
                f"Forrás: {item['lineage']['file']}, {item['lineage']['row']}. sor.")
    else:
        lines.append("Kiemelt eltérés nem található a vizsgált időszakban.")
    if missing:
        lines.append("")
        lines.append("Hiányzó adatok (nem becsüljük, jelezzük):")
        for item in missing:
            lines.append(f"- {item['site']}: {item['period']} hónap adata hiányzik.")
    if simulation:
        lines.append("")
        lines.append("Szimuláció:")
        for row in simulation:
            lines.append(
                f"- {row['site']}: jelenleg {format_value(row['current'], row.get('unit'))}, "
                f"szimulált érték {format_value(row['simulated'], row.get('unit'))} "
                f"({format_value(row['difference'], row.get('unit'))} eltérés)"
                + (f", Monte Carlo sáv p10–p90: "
                   f"{format_value(row['p10'], row.get('unit'))} – "
                   f"{format_value(row['p90'], row.get('unit'))}"
                   if row.get("p10") is not None else "")
                + ".")
    lines.append("")
    lines.append("Minden szám determinisztikus számítás eredménye, forrás-sorra "
                 "visszavezethető. A döntés emberi jóváhagyást igényel.")
    return "\n".join(lines)


def morning_brief_hu(tenant_name: str, date: str, events: list[dict],
                     open_tasks: list[dict]) -> str:
    lines = [f"Reggeli helyzetkép – {tenant_name}, {date}", ""]
    if events:
        lines.append(f"Éjszakai események ({len(events)}):")
        for event in events:
            lines.append(f"- {event.get('site', '?')}: {event.get('summary', '')}")
    else:
        lines.append("Éjszaka nem történt jelentett esemény.")
    lines.append("")
    if open_tasks:
        lines.append(f"Nyitott feladatok ({len(open_tasks)}):")
        for task in open_tasks:
            lines.append(f"- {task['id']}: {task.get('summary', '')} "
                         f"(felelős: {task.get('assignee', 'nincs kijelölve')})")
    else:
        lines.append("Nincs nyitott feladat.")
    return "\n".join(lines)
