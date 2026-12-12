"""Built-in OperationContracts wiring the pillars into one DAG.

load_records -> analyze -> report; simulate branches from analyze;
create_task is mutating and therefore staged behind approval.
Escalation is deterministic: overdue open tasks rise by age.
"""
from __future__ import annotations

from datetime import date

from .analyst import anomalies, simulate_budget
from .report import energy_report_hu
from .task_engine import TaskEngine


def _contract(name, requires, provides, permission="read", mutates=False,
              description=""):
    return {"schema_version": 1, "name": name, "version": "1.0.0", "requires": requires,
            "provides": provides, "permission": permission,
            "mutates": mutates, "description": description}


def build_engine() -> TaskEngine:
    engine = TaskEngine()

    def load_records(context, actor):
        return {"records": context.get("records", [])}

    def analyze(context, actor):
        return {"anomalies": anomalies(context["records"],
                                       context["metric"])}

    def simulate(context, actor):
        return {"simulation": simulate_budget(
            context["records"], context["metric"],
            context.get("change_ratio", -0.1))}

    def report(context, actor):
        return {"report_hu": energy_report_hu(
            context.get("tenant_name", "Citizen"),
            context.get("period", ""), context.get("anomalies", []),
            context.get("missing", []), context.get("simulation"))}

    def create_task(context, actor):
        return {"task_created": {"site": context.get("site"),
                                 "summary": context.get("summary"),
                                 "created_by": actor.get("id")}}

    engine.register(_contract("load_records", [], ["records"],
                              description="Adatok betöltése"), load_records)
    engine.register(_contract("analyze", ["records", "metric"],
                              ["anomalies"],
                              description="Anomália-elemzés"), analyze)
    engine.register(_contract("simulate", ["records", "metric"],
                              ["simulation"],
                              description="Költségvetési szimuláció"),
                    simulate)
    engine.register(_contract("report", ["anomalies"], ["report_hu"],
                              description="Vezetői jelentés"), report)
    engine.register(_contract("create_task", ["site", "summary"],
                              ["task_created"], permission="write",
                              mutates=True,
                              description="Terepi feladat létrehozása"),
                    create_task)
    return engine


def escalation_level(due_date: str, today: str | None = None) -> dict:
    """Deterministic escalation by overdue days."""
    today_date = date.fromisoformat(today) if today else date.today()
    overdue = (today_date - date.fromisoformat(due_date)).days
    if overdue <= 0:
        level, label = 0, "határidőn belül"
    elif overdue <= 2:
        level, label = 1, "emlékeztető a felelősnek"
    elif overdue <= 7:
        level, label = 2, "eszkaláció intézményvezetőhöz"
    else:
        level, label = 3, "eszkaláció polgármesterhez/ügyvezetőhöz"
    return {"overdue_days": max(overdue, 0), "level": level,
            "action_hu": label}
