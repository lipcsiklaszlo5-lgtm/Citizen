"""Citizen Core: goal-first, capability-based, durable workflow execution.

All business logic runs in registered deterministic capabilities. A language
model is not an executor, does not choose arbitrary functions, and is not
called by this runtime. Runs, checkpoints, approvals and hash-chained events
are persisted so read-only work can be safely resumed after restart.
"""
from __future__ import annotations

import calendar
import json
import re
import secrets
import sqlite3
import threading
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from statistics import median
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .contracts import validate
from .kernel import Rejected, canonical, digest


class GoalError(Exception):
    """Safe, user-facing workflow error."""


class GoalAccessError(GoalError):
    pass


class CapabilityCatalog:
    """Deterministic planner over explicitly registered OperationContracts."""

    def __init__(self):
        self.contracts: dict[str, dict] = {}
        self.handlers: dict[str, object] = {}
        self.providers: dict[str, str] = {}

    def register(self, contract: dict, handler) -> None:
        validate("operation_contract", contract)
        name = contract["name"]
        if name in self.contracts:
            raise GoalError(f"Duplicate capability: {name}")
        if not contract["provides"]:
            raise GoalError(f"Capability has no outputs: {name}")
        for output in contract["provides"]:
            if output in self.providers:
                raise GoalError(f"Ambiguous capability provider: {output}")
        self.contracts[name] = dict(contract)
        self.handlers[name] = handler
        for output in contract["provides"]:
            self.providers[output] = name

    def plan(self, goal_outputs: list[str], available: set[str]) -> list[str]:
        order, visiting = [], set()

        def visit(name):
            if name in order:
                return
            if name in visiting:
                raise GoalError("Capability dependency cycle detected")
            visiting.add(name)
            contract = self.contracts[name]
            for requirement in contract["requires"]:
                if requirement in available:
                    continue
                provider = self.providers.get(requirement)
                if provider is None:
                    raise GoalError(f"Unresolved goal input: {requirement}")
                visit(provider)
            visiting.remove(name)
            order.append(name)

        for output in goal_outputs:
            if output in available:
                continue
            provider = self.providers.get(output)
            if provider is None:
                raise GoalError(f"No registered capability provides: {output}")
            visit(provider)
        return order

    def plan_fingerprint(self, plan: list[str]) -> str:
        return digest([{ "name": name, "contract": self.contracts[name] }
                       for name in plan])


@dataclass
class CapabilityResult:
    outputs: dict
    evidence_refs: list[dict]


_ROLE_LEVEL = {
    "szolgaltato": 0, "karbantarto": 0,
    "intezmenyvezeto": 1, "telephelyvezeto": 1,
    "polgarmester": 2, "ugyvezeto": 2, "rendszergazda": 2,
}
_LEADERS = {"polgarmester", "ugyvezeto", "rendszergazda"}
_PERMISSION = {"read": 0, "write": 1, "admin": 2}
_GOALS = {"weekend_energy_review": ["work_product"]}


def _level(actor: dict) -> int:
    return _ROLE_LEVEL.get(actor.get("role"), -1)


def _valid_iso_date(value, label):
    if not isinstance(value, str):
        raise GoalError(f"{label}: ISO date required")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as error:
        raise GoalError(f"{label}: invalid ISO date") from error
    if parsed.isoformat() != value:
        raise GoalError(f"{label}: use YYYY-MM-DD")
    return parsed


def _parse_time(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed


def _fold(value):
    return "".join(c for c in unicodedata.normalize("NFKD", str(value).lower())
                   if not unicodedata.combining(c)).strip()


def interpret_goal_hu(sentence: str, today: date | None = None) -> dict:
    """Bounded Hungarian goal router: recognizes one workflow, never free tools."""
    if not isinstance(sentence, str) or len(sentence) > 4000:
        raise GoalError("A célleírás legfeljebb 4000 karakter lehet.")
    text = _fold(sentence)
    energy = any(term in text for term in ("energia", "fogyasztas", "villamosenergia"))
    weekend = any(term in text for term in ("hetvege", "hetvegi", "szombat", "vasarnap"))
    buildings = any(term in text for term in ("epulet", "onkormanyzat", "intezmeny"))
    if not (energy and weekend and buildings):
        return {"status": "not_goal"}
    dates = re.findall(r"(?<!\d)(20\d{2})-(0[1-9]|1[0-2])(?:-(0[1-9]|[12]\d|3[01]))?(?!\d)", sentence)
    start = end = None
    if len(dates) >= 2:
        def parse_match(item):
            year, month, day = item
            if day:
                return date(int(year), int(month), int(day)), date(int(year), int(month), int(day))
            last = calendar.monthrange(int(year), int(month))[1]
            return date(int(year), int(month), 1), date(int(year), int(month), last)
        start, _ = parse_match(dates[0]); _, end = parse_match(dates[1])
    elif len(dates) == 1:
        year, month, day = dates[0]
        if day:
            start = end = date(int(year), int(month), int(day))
        else:
            start = date(int(year), int(month), 1)
            end = date(int(year), int(month), calendar.monthrange(int(year), int(month))[1])
    else:
        relative = re.search(r"(?:elmult|utolso|elozo)?\s*(30|60|90)\s*nap", text)
        if relative:
            if today is not None:
                end = today
            else:
                try:
                    end = datetime.now(ZoneInfo("Europe/Budapest")).date()
                except ZoneInfoNotFoundError:
                    end = date.today()
            start = end - timedelta(days=int(relative.group(1)) - 1)
    if start is None or end is None:
        return {"status": "clarification", "goal_type": "weekend_energy_review",
                "question_hu": "Melyik időszakot vizsgáljam? Válassz 30 vagy 90 napot, vagy adj meg dátumtartományt.",
                "suggestions": [30, 90]}
    if end < start:
        return {"status": "clarification", "goal_type": "weekend_energy_review",
                "question_hu": "A megadott dátumok sorrendje nem egyértelmű; add meg újra a kezdő és záró dátumot."}
    return {"status": "matched", "goal_type": "weekend_energy_review",
            "period_from": start.isoformat(), "period_to": end.isoformat()}


def _capability(name, requires, provides, description, permission="read", mutates=False):
    return {"schema_version": 1, "name": name, "version": "1.0.0",
            "requires": requires, "provides": provides,
            "permission": permission, "mutates": mutates,
            "description": description}


class GoalRuntime:
    def __init__(self, db: sqlite3.Connection, catalog: CapabilityCatalog):
        self.db = db
        self.db.row_factory = sqlite3.Row
        self.catalog = catalog
        self._lock = threading.RLock()
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS goal_runs(
          tenant_id TEXT NOT NULL, run_id TEXT NOT NULL, goal_type TEXT NOT NULL,
          status TEXT NOT NULL, owner_id TEXT NOT NULL, created_at TEXT NOT NULL,
          updated_at TEXT NOT NULL, input_json TEXT NOT NULL, context_json TEXT NOT NULL,
          plan_json TEXT NOT NULL, plan_hash TEXT NOT NULL, result_json TEXT,
          question_hu TEXT, PRIMARY KEY(tenant_id,run_id));
        CREATE INDEX IF NOT EXISTS idx_goal_runs_owner
          ON goal_runs(tenant_id,owner_id,created_at);
        CREATE TABLE IF NOT EXISTS goal_steps(
          tenant_id TEXT NOT NULL, run_id TEXT NOT NULL, seq INTEGER NOT NULL,
          capability TEXT NOT NULL, status TEXT NOT NULL, input_hash TEXT,
          output_json TEXT, output_hash TEXT, evidence_json TEXT NOT NULL DEFAULT '[]',
          approval_id TEXT, started_at TEXT, finished_at TEXT, error_json TEXT,
          PRIMARY KEY(tenant_id,run_id,seq));
        CREATE TABLE IF NOT EXISTS goal_approvals(
          tenant_id TEXT NOT NULL, approval_id TEXT NOT NULL, run_id TEXT NOT NULL,
          step_seq INTEGER NOT NULL, content_json TEXT NOT NULL, content_hash TEXT NOT NULL,
          status TEXT NOT NULL, created_by TEXT NOT NULL, created_at TEXT NOT NULL,
          decided_by TEXT, decided_at TEXT,
          PRIMARY KEY(tenant_id,approval_id));
        CREATE TABLE IF NOT EXISTS goal_events(
          tenant_id TEXT NOT NULL, run_id TEXT NOT NULL, seq INTEGER NOT NULL,
          actor_id TEXT NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL,
          created_at TEXT NOT NULL, prev_hash TEXT NOT NULL, hash TEXT NOT NULL,
          PRIMARY KEY(tenant_id,run_id,seq));
        """)

    @staticmethod
    def _authorize(actor, permission="read"):
        if not isinstance(actor, dict) or not actor.get("id"):
            raise GoalAccessError("Authenticated actor required")
        needed = _PERMISSION.get(permission, 99)
        if _level(actor) < needed:
            raise GoalAccessError("A feladathoz nincs megfelelő jogosultság.")

    def _emit(self, tenant, run_id, actor_id, kind, payload):
        row = self.db.execute(
            "SELECT seq,hash FROM goal_events WHERE tenant_id=? AND run_id=? "
            "ORDER BY seq DESC LIMIT 1", (tenant, run_id)).fetchone()
        seq, previous = (row[0] + 1, row[1]) if row else (1, "0" * 64)
        created_at = datetime.now(timezone.utc).isoformat()
        event = {"tenant_id": tenant, "run_id": run_id, "seq": seq,
                 "actor_id": actor_id, "kind": kind, "payload": payload,
                 "created_at": created_at, "prev_hash": previous}
        event_hash = digest(event)
        self.db.execute("INSERT INTO goal_events VALUES (?,?,?,?,?,?,?,?,?)",
            (tenant, run_id, seq, actor_id, kind, canonical(payload), created_at,
             previous, event_hash))
        return event_hash

    def _load_run(self, tenant, run_id):
        row = self.db.execute("SELECT * FROM goal_runs WHERE tenant_id=? AND run_id=?",
                              (tenant, run_id)).fetchone()
        if row is None:
            raise GoalError("A Citizen Core futás nem található.")
        return row

    def _authorize_run(self, row, actor):
        self._authorize(actor, "read")
        if row["owner_id"] != actor["id"] and actor.get("role") not in _LEADERS:
            raise GoalAccessError("Ez a futás másik felhasználóhoz tartozik.")

    def create_goal(self, tenant: str, goal_type: str, request: dict,
                    actor: dict) -> dict:
        self._authorize(actor, "read")
        if goal_type not in _GOALS or not isinstance(request, dict):
            raise GoalError("Ismeretlen cél. Támogatott: weekend_energy_review")
        start = _valid_iso_date(request.get("period_from"), "period_from")
        end = _valid_iso_date(request.get("period_to"), "period_to")
        if end < start:
            raise GoalError("A vizsgálati időszak vége nem lehet korábbi a kezdeténél.")
        if (end - start).days > 366:
            raise GoalError("Egy futás legfeljebb 367 naptári napot vizsgálhat.")
        facility_ids = request.get("facility_ids", [])
        if not isinstance(facility_ids, list) or len(facility_ids) > 200 \
                or any(not isinstance(item, str) or not item or len(item) > 128
                       for item in facility_ids) or len(set(facility_ids)) != len(facility_ids):
            raise GoalError("facility_ids: legfeljebb 200 egyedi szöveges azonosító adható meg.")
        try:
            ZoneInfo("Europe/Budapest")
        except ZoneInfoNotFoundError as error:
            raise GoalError("A Europe/Budapest időzóna-adatbázis nem érhető el.") from error
        inputs = {"tenant_id": tenant, "period_from": start.isoformat(),
                  "period_to": end.isoformat(), "facility_ids": facility_ids,
                  "timezone": "Europe/Budapest"}
        plan = self.catalog.plan(_GOALS[goal_type], set(inputs))
        plan_hash = self.catalog.plan_fingerprint(plan)
        run_id = secrets.token_hex(16)
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self.db:
            self.db.execute("INSERT INTO goal_runs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (tenant, run_id, goal_type, "planned", actor["id"], now, now,
                 canonical(inputs), canonical(inputs), canonical(plan), plan_hash, None, None))
            for seq, name in enumerate(plan, 1):
                self.db.execute("INSERT INTO goal_steps "
                    "(tenant_id,run_id,seq,capability,status) VALUES (?,?,?,?,?)",
                    (tenant, run_id, seq, name, "pending"))
            self._emit(tenant, run_id, actor["id"], "goal.created", {
                "goal_type": goal_type, "input_hash": digest(inputs),
                "plan_hash": plan_hash, "plan": plan})
        return self.run(tenant, run_id, actor)

    def _safe_view(self, tenant, run_id, actor):
        row = self._load_run(tenant, run_id)
        self._authorize_run(row, actor)
        steps = self.db.execute("SELECT * FROM goal_steps WHERE tenant_id=? AND run_id=? ORDER BY seq",
                                (tenant, run_id)).fetchall()
        audit = self._verify_run_state(row)
        step_views = []
        for step in steps:
            try:
                evidence = json.loads(step["evidence_json"] or "[]")
            except (ValueError, TypeError):
                evidence = []
                audit = {"valid": False, "events": audit["events"], "head": audit.get("head"),
                    "event_log": audit.get("event_log", [])}
            if step["output_json"] is not None:
                try:
                    output = json.loads(step["output_json"])
                    if digest(output) != step["output_hash"]:
                        audit = {"valid": False, "events": audit["events"], "head": audit.get("head"),
                    "event_log": audit.get("event_log", [])}
                except (ValueError, TypeError):
                    audit = {"valid": False, "events": audit["events"], "head": audit.get("head"),
                    "event_log": audit.get("event_log", [])}
            try:
                error_data = json.loads(step["error_json"]) if step["error_json"] else None
            except (ValueError, TypeError):
                error_data = {"code": "corrupt_step_error"}
                audit = {"valid": False, "events": audit["events"], "head": audit.get("head"),
                    "event_log": audit.get("event_log", [])}
            step_views.append({"seq": step["seq"], "capability": step["capability"],
                "description_hu": self.catalog.contracts[step["capability"]].get("description", step["capability"]),
                "status": step["status"], "input_hash": step["input_hash"],
                "output_hash": step["output_hash"], "evidence_count": len(evidence),
                "evidence_refs": evidence, "approval_id": step["approval_id"],
                "error": error_data})
        try:
            result = json.loads(row["result_json"]) if row["result_json"] else None
        except (ValueError, TypeError):
            result = None
            audit = {"valid": False, "events": audit["events"], "head": audit.get("head"),
                    "event_log": audit.get("event_log", [])}
        if row["status"] == "completed":
            terminal = next((s for s in reversed(steps)
                             if s["status"] == "done" and s["output_json"]), None)
            if terminal is None:
                audit = {"valid": False, "events": audit["events"], "head": audit.get("head"),
                    "event_log": audit.get("event_log", [])}
            else:
                try:
                    terminal_output = json.loads(terminal["output_json"])
                    expected = terminal_output.get("work_product")
                except (ValueError, TypeError):
                    expected = None
                if expected is None or result is None or digest(expected) != digest(result):
                    audit = {"valid": False, "events": audit["events"], "head": audit.get("head"),
                    "event_log": audit.get("event_log", [])}
        return {"run_id": run_id, "goal_type": row["goal_type"], "status": row["status"],
                "created_at": row["created_at"], "updated_at": row["updated_at"],
                "question_hu": row["question_hu"], "steps": step_views,
                "work_product": result, "audit": audit}

    def _verify_events(self, tenant, run_id):
        previous, expected, event_log = "0" * 64, 1, []
        for row in self.db.execute("SELECT * FROM goal_events WHERE tenant_id=? AND run_id=? ORDER BY seq",
                                   (tenant, run_id)):
            try:
                payload = json.loads(row["payload"])
            except (ValueError, TypeError):
                return {"valid": False, "events": expected - 1, "head": previous,
                        "event_log": event_log}
            event = {"tenant_id": tenant, "run_id": run_id, "seq": row["seq"],
                     "actor_id": row["actor_id"], "kind": row["kind"],
                     "payload": payload, "created_at": row["created_at"],
                     "prev_hash": row["prev_hash"]}
            if row["seq"] != expected or row["prev_hash"] != previous or digest(event) != row["hash"]:
                return {"valid": False, "events": expected - 1, "head": previous,
                        "event_log": event_log}
            event_log.append({**event, "hash": row["hash"]})
            expected, previous = expected + 1, row["hash"]
        return {"valid": True, "events": expected - 1,
                "head": previous if expected > 1 else None, "event_log": event_log}

    def _verify_run_state(self, run_row):
        tenant, run_id = run_row["tenant_id"], run_row["run_id"]
        audit = self._verify_events(tenant, run_id)
        if not audit["valid"]:
            return audit
        try:
            initial = json.loads(run_row["input_json"])
            plan = json.loads(run_row["plan_json"])
            context = json.loads(run_row["context_json"])
        except (ValueError, TypeError):
            return {"valid": False, "events": audit["events"], "head": audit.get("head"),
                    "event_log": audit.get("event_log", [])}
        if self.catalog.plan_fingerprint(plan) != run_row["plan_hash"]:
            return {"valid": False, "events": audit["events"], "head": audit.get("head"),
                    "event_log": audit.get("event_log", [])}
        event_rows = self.db.execute("SELECT seq,kind,payload FROM goal_events "
            "WHERE tenant_id=? AND run_id=? ORDER BY seq", (tenant, run_id)).fetchall()
        parsed_events = []
        try:
            parsed_events = [{"kind": item["kind"], "payload": json.loads(item["payload"])}
                             for item in event_rows]
        except (ValueError, TypeError):
            return {"valid": False, "events": audit["events"], "head": audit.get("head"),
                    "event_log": audit.get("event_log", [])}
        created = next((item["payload"] for item in parsed_events
                        if item["kind"] == "goal.created"), None)
        if not created or created.get("input_hash") != digest(initial) \
                or created.get("plan_hash") != run_row["plan_hash"] or created.get("plan") != plan:
            return {"valid": False, "events": audit["events"], "head": audit.get("head"),
                    "event_log": audit.get("event_log", [])}
        steps = self.db.execute("SELECT * FROM goal_steps WHERE tenant_id=? AND run_id=? ORDER BY seq",
                                (tenant, run_id)).fetchall()
        if len(steps) != len(plan) or [step["capability"] for step in steps] != plan:
            return {"valid": False, "events": audit["events"], "head": audit.get("head"),
                    "event_log": audit.get("event_log", [])}
        rebuilt = dict(initial)
        for step in steps:
            if step["status"] == "done":
                required = self.catalog.contracts[step["capability"]]["requires"]
                if any(key not in rebuilt for key in required) or \
                        digest({key: rebuilt[key] for key in required}) != step["input_hash"]:
                    return {"valid": False, "events": audit["events"], "head": audit.get("head"),
                    "event_log": audit.get("event_log", [])}
                try:
                    output = json.loads(step["output_json"])
                    evidence = json.loads(step["evidence_json"] or "[]")
                except (ValueError, TypeError):
                    return {"valid": False, "events": audit["events"], "head": audit.get("head"),
                    "event_log": audit.get("event_log", [])}
                if digest(output) != step["output_hash"]:
                    return {"valid": False, "events": audit["events"], "head": audit.get("head"),
                    "event_log": audit.get("event_log", [])}
                completed = next((item["payload"] for item in parsed_events
                    if item["kind"] == "capability.completed" and item["payload"].get("step") == step["seq"]), None)
                if not completed or completed.get("output_hash") != step["output_hash"] \
                        or completed.get("input_hash") != step["input_hash"] \
                        or completed.get("evidence_hash") != digest(evidence):
                    return {"valid": False, "events": audit["events"], "head": audit.get("head"),
                    "event_log": audit.get("event_log", [])}
                rebuilt.update(output)
            elif step["output_json"] is not None or step["output_hash"] is not None:
                return {"valid": False, "events": audit["events"], "head": audit.get("head"),
                    "event_log": audit.get("event_log", [])}
            if step["approval_id"]:
                approval = self.db.execute("SELECT content_json,content_hash,status FROM goal_approvals "
                    "WHERE tenant_id=? AND approval_id=?", (tenant, step["approval_id"])).fetchone()
                if approval is None:
                    return {"valid": False, "events": audit["events"], "head": audit.get("head"),
                    "event_log": audit.get("event_log", [])}
                try:
                    approval_body = json.loads(approval["content_json"])
                    if digest(approval_body) != approval["content_hash"]:
                        return {"valid": False, "events": audit["events"], "head": audit.get("head"),
                    "event_log": audit.get("event_log", [])}
                    requested = next((item["payload"] for item in parsed_events
                        if item["kind"] == "approval.requested" and
                        item["payload"].get("approval_id") == step["approval_id"]), None)
                    if not requested or requested.get("content_hash") != approval["content_hash"]:
                        return {"valid": False, "events": audit["events"], "head": audit.get("head"),
                    "event_log": audit.get("event_log", [])}
                    if approval_body.get("input_hash") != step["input_hash"]:
                        return {"valid": False, "events": audit["events"], "head": audit.get("head"),
                    "event_log": audit.get("event_log", [])}
                    if approval["status"] != "pending":
                        decision = next((item["payload"] for item in parsed_events
                            if item["kind"] == "approval.decided" and
                            item["payload"].get("approval_id") == step["approval_id"]), None)
                        if not decision or decision.get("content_hash") != approval["content_hash"] \
                                or decision.get("decision") != approval["status"]:
                            return {"valid": False, "events": audit["events"], "head": audit.get("head"),
                    "event_log": audit.get("event_log", [])}
                except (ValueError, TypeError):
                    return {"valid": False, "events": audit["events"], "head": audit.get("head"),
                    "event_log": audit.get("event_log", [])}
        if digest(rebuilt) != digest(context):
            return {"valid": False, "events": audit["events"], "head": audit.get("head"),
                    "event_log": audit.get("event_log", [])}
        completed = next((item["payload"] for item in parsed_events
                          if item["kind"] == "goal.completed"), None)
        if completed:
            try:
                stored_result = json.loads(run_row["result_json"]) if run_row["result_json"] else None
            except (ValueError, TypeError):
                stored_result = None
            if run_row["status"] != "completed" or stored_result is None or \
                    digest(stored_result) != digest(context.get("work_product")) or \
                    completed.get("work_product_hash") != digest(context.get("work_product")):
                return {"valid": False, "events": audit["events"], "head": audit.get("head"),
                    "event_log": audit.get("event_log", [])}
        elif run_row["status"] == "completed":
            return {"valid": False, "events": audit["events"], "head": audit.get("head"),
                    "event_log": audit.get("event_log", [])}
        required_status = {"awaiting_approval": "awaiting_approval", "paused": "approved",
                           "rejected": "rejected", "interrupted": "interrupted", "failed": "failed"}.get(run_row["status"])
        if required_status and not any(step["status"] == required_status for step in steps):
            return {"valid": False, "events": audit["events"], "head": audit.get("head"),
                    "event_log": audit.get("event_log", [])}
        return audit

    def _persist_state(self, tenant, run_id, status, context, result=None, question=None):
        self.db.execute("UPDATE goal_runs SET status=?,context_json=?,result_json=?,question_hu=?,updated_at=? "
                        "WHERE tenant_id=? AND run_id=?",
            (status, canonical(context), canonical(result) if result is not None else None,
             question, datetime.now(timezone.utc).isoformat(), tenant, run_id))

    def _event_for_step(self, tenant, run_id, actor, kind, seq, capability, **details):
        payload = {"step": seq, "capability": capability, **details}
        self._emit(tenant, run_id, actor.get("id", "unknown"), kind, payload)

    def run(self, tenant: str, run_id: str, actor: dict) -> dict:
        with self._lock:
            row = self._load_run(tenant, run_id)
            self._authorize_run(row, actor)
            if not self._verify_run_state(row)["valid"]:
                raise GoalError("A futás vagy bizonyítéklánc integritása sérült; végrehajtás leállítva.")
            if row["status"] in {"completed", "awaiting_approval", "rejected", "interrupted"}:
                return self._safe_view(tenant, run_id, actor)
            plan = json.loads(row["plan_json"])
            if self.catalog.plan_fingerprint(plan) != row["plan_hash"]:
                raise GoalError("A futás capability-terve megváltozott; folytatás megtagadva.")
            context = json.loads(row["context_json"])
            self._authorize(actor, "read")
            for step in self.db.execute("SELECT * FROM goal_steps WHERE tenant_id=? AND run_id=? ORDER BY seq",
                                        (tenant, run_id)).fetchall():
                status, seq, name = step["status"], step["seq"], step["capability"]
                contract, handler = self.catalog.contracts[name], self.catalog.handlers[name]
                if status == "done":
                    continue
                if status == "awaiting_approval":
                    return self._safe_view(tenant, run_id, actor)
                if status == "rejected":
                    return self._safe_view(tenant, run_id, actor)
                if status == "running":
                    # A crashed write has an unknowable outcome; fail closed.
                    if contract["mutates"]:
                        with self.db:
                            self.db.execute("UPDATE goal_steps SET status='interrupted' WHERE tenant_id=? AND run_id=? AND seq=?",
                                            (tenant, run_id, seq))
                            self._persist_state(tenant, run_id, "interrupted", context)
                            self._event_for_step(tenant, run_id, actor, "capability.interrupted", seq, name,
                                                 reason="unknown write outcome")
                        return self._safe_view(tenant, run_id, actor)
                    with self.db:
                        self.db.execute("UPDATE goal_steps SET status='pending' WHERE tenant_id=? AND run_id=? AND seq=?",
                                        (tenant, run_id, seq))
                if status == "failed":
                    return self._safe_view(tenant, run_id, actor)
                if _level(actor) < _PERMISSION[contract["permission"]]:
                    raise GoalAccessError(f"A(z) {name} capability jogosultsága megtagadva.")
                missing = [key for key in contract["requires"] if key not in context]
                if missing:
                    question = "A feladat folytatásához hiányzik: " + ", ".join(missing)
                    with self.db:
                        self._persist_state(tenant, run_id, "waiting_for_input", context, question=question)
                        self._event_for_step(tenant, run_id, actor, "goal.waiting_for_input", seq, name,
                                             missing=missing)
                    return self._safe_view(tenant, run_id, actor)
                step_inputs = {key: context[key] for key in contract["requires"]}
                input_hash = digest(step_inputs)
                if contract["mutates"]:
                    if status != "approved":
                        approval_id = secrets.token_hex(16)
                        approval_body = {"run_id": run_id, "step": seq, "capability": name,
                            "capability_hash": digest(contract), "input_hash": input_hash,
                            "input_snapshot": step_inputs,
                            "summary_hu": contract.get("description", name)}
                        content_hash = digest(approval_body)
                        now = datetime.now(timezone.utc).isoformat()
                        with self.db:
                            self.db.execute("INSERT INTO goal_approvals VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                                (tenant, approval_id, run_id, seq, canonical(approval_body), content_hash,
                                 "pending", actor["id"], now, None, None))
                            self.db.execute("UPDATE goal_steps SET status='awaiting_approval',input_hash=?,approval_id=? "
                                            "WHERE tenant_id=? AND run_id=? AND seq=?",
                                (input_hash, approval_id, tenant, run_id, seq))
                            self._persist_state(tenant, run_id, "awaiting_approval", context)
                            self._event_for_step(tenant, run_id, actor, "approval.requested", seq, name,
                                                 approval_id=approval_id, content_hash=content_hash,
                                                 input_hash=input_hash)
                        return self._safe_view(tenant, run_id, actor)
                    approval = self.db.execute("SELECT * FROM goal_approvals WHERE tenant_id=? AND approval_id=?",
                                               (tenant, step["approval_id"])).fetchone()
                    if approval is None or approval["status"] != "approved":
                        raise GoalError("A mutáló lépéshez érvényes jóváhagyás kell.")
                    approval_body = json.loads(approval["content_json"])
                    if digest(approval_body) != approval["content_hash"] or \
                            approval_body["input_hash"] != input_hash or \
                            approval_body["capability_hash"] != digest(contract):
                        raise GoalError("A jóváhagyott bemenet vagy capability megváltozott.")
                started = datetime.now(timezone.utc).isoformat()
                with self.db:
                    self.db.execute("UPDATE goal_steps SET status='running',input_hash=?,started_at=?,error_json=NULL "
                                    "WHERE tenant_id=? AND run_id=? AND seq=?",
                                    (input_hash, started, tenant, run_id, seq))
                    self._persist_state(tenant, run_id, "running", context)
                    self._event_for_step(tenant, run_id, actor, "capability.started", seq, name,
                                         input_hash=input_hash, mutates=contract["mutates"])
                try:
                    result = handler(step_inputs, actor, f"{run_id}:{seq}")
                    if not isinstance(result, CapabilityResult):
                        raise GoalError(f"Capability {name} returned an invalid result envelope")
                    if not isinstance(result.outputs, dict) or set(result.outputs) != set(contract["provides"]):
                        raise GoalError(f"Capability {name} violated its declared output contract")
                    if not isinstance(result.evidence_refs, list):
                        raise GoalError(f"Capability {name} returned invalid evidence references")
                    output_hash = digest(result.outputs)
                    evidence_refs = result.evidence_refs
                    for ref in evidence_refs:
                        if not isinstance(ref, dict) or not ref.get("object_id") or not ref.get("object_hash"):
                            raise GoalError(f"Capability {name} returned an unbound evidence reference")
                    canonical(evidence_refs)
                except Exception as error:
                    safe_error = {"code": type(error).__name__, "message": str(error)[:300]}
                    with self.db:
                        self.db.execute("UPDATE goal_steps SET status='failed',finished_at=?,error_json=? "
                                        "WHERE tenant_id=? AND run_id=? AND seq=?",
                            (datetime.now(timezone.utc).isoformat(), canonical(safe_error), tenant, run_id, seq))
                        self._persist_state(tenant, run_id, "failed", context)
                        self._event_for_step(tenant, run_id, actor, "capability.failed", seq, name,
                                             input_hash=input_hash, error=safe_error)
                    return self._safe_view(tenant, run_id, actor)
                context.update(result.outputs)
                finished = datetime.now(timezone.utc).isoformat()
                with self.db:
                    self.db.execute("UPDATE goal_steps SET status='done',output_json=?,output_hash=?,evidence_json=?,finished_at=? "
                                    "WHERE tenant_id=? AND run_id=? AND seq=?",
                        (canonical(result.outputs), output_hash, canonical(evidence_refs), finished,
                         tenant, run_id, seq))
                    self._persist_state(tenant, run_id, "running", context)
                    self._event_for_step(tenant, run_id, actor, "capability.completed", seq, name,
                        input_hash=input_hash, output_hash=output_hash,
                        evidence_hash=digest(evidence_refs), evidence_count=len(evidence_refs))
            product = context.get("work_product")
            if product is None:
                raise GoalError("Workflow ended without its declared work product")
            with self.db:
                self._persist_state(tenant, run_id, "completed", context, result=product)
                self._emit(tenant, run_id, actor["id"], "goal.completed", {
                    "work_product_hash": digest(product), "status": product.get("status")})
            return self._safe_view(tenant, run_id, actor)

    def resume(self, tenant: str, run_id: str, actor: dict) -> dict:
        with self._lock:
            row = self._load_run(tenant, run_id)
            self._authorize_run(row, actor)
            if not self._verify_run_state(row)["valid"]:
                raise GoalError("A futás vagy bizonyítéklánc integritása sérült; folytatás leállítva.")
            if row["status"] == "failed":
                failed = self.db.execute("SELECT seq,capability FROM goal_steps WHERE tenant_id=? AND run_id=? AND status='failed'",
                                         (tenant, run_id)).fetchone()
                if failed is None or self.catalog.contracts[failed["capability"]]["mutates"]:
                    raise GoalError("A failed mutáló lépés nem indítható újra automatikusan.")
                with self.db:
                    self.db.execute("UPDATE goal_steps SET status='pending',error_json=NULL WHERE tenant_id=? AND run_id=? AND seq=?",
                                    (tenant, run_id, failed["seq"]))
                    context = json.loads(row["context_json"])
                    self._persist_state(tenant, run_id, "planned", context)
                    self._emit(tenant, run_id, actor["id"], "goal.retry_requested",
                               {"step": failed["seq"], "capability": failed["capability"]})
            elif row["status"] == "interrupted":
                raise GoalError("A futás megszakadt; az esetleges külső mellékhatás emberi egyeztetést igényel.")
        return self.run(tenant, run_id, actor)

    def decide_approval(self, tenant: str, run_id: str, approval_id: str,
                        approve: bool, actor: dict) -> dict:
        if type(approve) is not bool:
            raise GoalError("approve must be boolean")
        if actor.get("role") not in _LEADERS:
            raise GoalAccessError("Jóváhagyáshoz vezetői jogosultság kell.")
        row = self._load_run(tenant, run_id)
        self._authorize_run(row, actor)
        if not self._verify_run_state(row)["valid"]:
            raise GoalError("A futás vagy jóváhagyási nyomvonal integritása sérült.")
        with self._lock, self.db:
            approval = self.db.execute("SELECT * FROM goal_approvals WHERE tenant_id=? AND run_id=? AND approval_id=?",
                                       (tenant, run_id, approval_id)).fetchone()
            if approval is None or approval["status"] != "pending":
                raise GoalError("Ismeretlen vagy már eldöntött jóváhagyás.")
            body = json.loads(approval["content_json"])
            if digest(body) != approval["content_hash"]:
                raise GoalError("A jóváhagyási kártya integritása sérült.")
            status = "approved" if approve else "rejected"
            self.db.execute("UPDATE goal_approvals SET status=?,decided_by=?,decided_at=? "
                            "WHERE tenant_id=? AND approval_id=? AND status='pending'",
                (status, actor["id"], datetime.now(timezone.utc).isoformat(), tenant, approval_id))
            self.db.execute("UPDATE goal_steps SET status=? WHERE tenant_id=? AND run_id=? AND seq=? "
                            "AND approval_id=? AND status='awaiting_approval'",
                ("approved" if approve else "rejected", tenant, run_id, approval["step_seq"], approval_id))
            context = json.loads(row["context_json"])
            self._persist_state(tenant, run_id, "paused" if approve else "rejected", context)
            self._emit(tenant, run_id, actor["id"], "approval.decided",
                {"approval_id": approval_id, "step": approval["step_seq"],
                 "decision": status, "content_hash": approval["content_hash"]})
        return self._safe_view(tenant, run_id, actor)

    def get_run(self, tenant: str, run_id: str, actor: dict) -> dict:
        return self._safe_view(tenant, run_id, actor)

    def list_runs(self, tenant: str, actor: dict, limit: int = 20) -> list[dict]:
        self._authorize(actor, "read")
        if type(limit) is not int or not 1 <= limit <= 100:
            raise GoalError("invalid run limit")
        if actor.get("role") in _LEADERS:
            rows = self.db.execute("SELECT run_id,goal_type,status,owner_id,created_at,updated_at "
                "FROM goal_runs WHERE tenant_id=? ORDER BY created_at DESC LIMIT ?", (tenant, limit)).fetchall()
        else:
            rows = self.db.execute("SELECT run_id,goal_type,status,owner_id,created_at,updated_at "
                "FROM goal_runs WHERE tenant_id=? AND owner_id=? ORDER BY created_at DESC LIMIT ?",
                (tenant, actor["id"], limit)).fetchall()
        return [dict(row) for row in rows]


def build_citizen_core(db: sqlite3.Connection, twin) -> GoalRuntime:
    catalog = CapabilityCatalog()

    def resolve_scope(inputs, actor, execution_id):
        graph = twin.graph(inputs["tenant_id"], actor, "elemzes")
        if not graph["audit"]["valid"]:
            raise GoalError("A gráf auditlánca nem érvényes; elemzés leállítva.")
        facilities = [obj for obj in graph["objects"]
                      if obj["type"] == "Facility" and obj["props"].get("facility_kind") == "building"]
        selected = inputs["facility_ids"]
        gaps = []
        if selected:
            wanted = {item if item.startswith("city.") else "city." + item for item in selected}
            by_id = {obj["id"]: obj for obj in facilities}
            gaps.extend({"facility_id": item, "reason": "not_found_or_not_a_building"}
                        for item in sorted(wanted - set(by_id)))
            facilities = [by_id[item] for item in sorted(wanted & set(by_id))]
        elif not facilities:
            gaps.append({"reason": "no_municipal_buildings_in_scope"})
        refs = []
        simplified = []
        for obj in facilities:
            evidence = {"object_id": obj["id"], "object_hash": digest(obj),
                        "source_ref": obj["provenance"]["source_ref"],
                        "verification": obj["provenance"]["verification"]}
            refs.append(evidence)
            simplified.append({"id": obj["id"], "name": obj["props"].get("name", obj["id"]),
                               "state": obj.get("state"), "provenance": obj["provenance"],
                               "source_id": obj["source_id"], "object_hash": digest(obj)})
        return CapabilityResult({"facilities": simplified, "scope_gaps": gaps,
                                 "scope_graph_truncated": graph.get("truncated", False)}, refs)

    def load_evidence(inputs, actor, execution_id):
        graph = twin.graph(inputs["tenant_id"], actor, "elemzes")
        if not graph["audit"]["valid"]:
            raise GoalError("A gráf auditlánca nem érvényes; adatbetöltés leállítva.")
        zone = ZoneInfo(inputs["timezone"])
        start = date.fromisoformat(inputs["period_from"])
        end = date.fromisoformat(inputs["period_to"])
        history_start = start - timedelta(days=90)
        facility_ids = {item["id"] for item in inputs["facilities"]}
        object_by_id = {obj["id"]: obj for obj in graph["objects"]}
        observed_targets = {}
        affected_targets = {}
        for edge in graph["relationships"]:
            if edge["type"] == "observes" and edge["target"] in facility_ids:
                observed_targets.setdefault(edge["source"], set()).add(edge["target"])
            if edge["type"] == "affects" and edge["target"] in facility_ids:
                affected_targets.setdefault(edge["source"], set()).add(edge["target"])
        aliases = {"energy", "energia", "energy_consumption", "energiafogyasztas",
                   "electricity_kwh", "villamosenergia"}
        observations, event_records = [], []
        refs = []
        coverage = {facility_id: {"readings_in_period": 0, "weekend_readings": 0,
                                  "baseline_readings": 0} for facility_id in facility_ids}
        for object_id, targets in observed_targets.items():
            obj = object_by_id.get(object_id)
            if not obj or obj["type"] != "Observation" \
                    or _fold(obj["props"].get("metric", "")) not in aliases:
                continue
            timestamp = _parse_time(obj["provenance"]["valid_time"]["from"])
            if timestamp is None:
                continue
            local = timestamp.astimezone(zone)
            if local.date() < history_start or local.date() > end:
                continue
            value = obj["props"].get("value")
            if not isinstance(value, (int, float)) or isinstance(value, bool):
                continue
            unit = str(obj["props"].get("unit", ""))
            item = {"id": obj["id"], "facility_id": sorted(targets)[0],
                "value": value, "unit": unit, "local_date": local.date().isoformat(),
                "local_weekday": local.weekday(), "at": timestamp.isoformat(),
                "source_ref": obj["provenance"]["source_ref"],
                "verification": obj["provenance"]["verification"],
                "confidence": obj["provenance"]["confidence"],
                "observed_at": obj["provenance"]["observed_at"],
                "object_hash": digest(obj)}
            observations.append(item)
            refs.append({"object_id": obj["id"], "object_hash": item["object_hash"],
                         "source_ref": item["source_ref"], "observed_at": item["observed_at"]})
            if start <= local.date() <= end:
                coverage[item["facility_id"]]["readings_in_period"] += 1
                if local.weekday() >= 5:
                    coverage[item["facility_id"]]["weekend_readings"] += 1
            elif local.weekday() >= 5:
                coverage[item["facility_id"]]["baseline_readings"] += 1
        for object_id, targets in affected_targets.items():
            obj = object_by_id.get(object_id)
            if not obj or obj["type"] not in {"Event", "WorkOrder", "Shipment"}:
                continue
            timestamp = _parse_time(obj["props"].get("occurred_at")) or \
                        _parse_time(obj["provenance"]["valid_time"]["from"])
            if timestamp is None:
                continue
            local = timestamp.astimezone(zone)
            if local.date() < start - timedelta(days=1) or local.date() > end + timedelta(days=1):
                continue
            event = {"id": obj["id"], "type": obj["type"],
                "facility_ids": sorted(targets), "name": obj["props"].get("name", obj["id"]),
                "state": obj.get("state"), "severity": obj["props"].get("severity"),
                "at": timestamp.isoformat(), "source_ref": obj["provenance"]["source_ref"],
                "verification": obj["provenance"]["verification"], "object_hash": digest(obj)}
            event_records.append(event)
            refs.append({"object_id": obj["id"], "object_hash": event["object_hash"],
                         "source_ref": event["source_ref"]})
        gaps = list(inputs["scope_gaps"])
        if not event_records:
            gaps.append({"reason": "no_operational_events_in_graph",
                         "detail": "Nincs eseményrekord a gráfban; a külső eseményforrások teljessége nincs igazolva."})
        if graph.get("truncated"):
            gaps.append({"reason": "graph_read_limit_reached", "detail": "A gráf olvasási korlátja miatt a lefedettség nem teljes."})
        return CapabilityResult({"energy_observations": observations,
            "operational_events": event_records, "coverage": coverage,
            "data_load_gaps": gaps, "source_graph_truncated": graph.get("truncated", False)}, refs)

    def detect_weekend_energy(inputs, actor, execution_id):
        zone = ZoneInfo(inputs["timezone"])
        start, end = date.fromisoformat(inputs["period_from"]), date.fromisoformat(inputs["period_to"])
        grouped = {}
        for item in inputs["energy_observations"]:
            local_day = date.fromisoformat(item["local_date"])
            if item["local_weekday"] >= 5:
                grouped.setdefault((item["facility_id"], item["unit"], local_day), []).append(item)
        anomalies, gaps = [], list(inputs["data_load_gaps"])
        for facility in inputs["facilities"]:
            fid = facility["id"]
            target_days = sorted(day for (facility_id, _unit, day) in grouped
                                 if facility_id == fid and start <= day <= end)
            if not target_days:
                if inputs["coverage"].get(fid, {}).get("weekend_readings", 0) == 0:
                    gaps.append({"facility_id": fid, "reason": "no_weekend_energy_readings"})
                continue
            units = sorted({unit for facility_id, unit, day in grouped
                            if facility_id == fid and start <= day <= end})
            for unit in units:
                days = sorted(day for (facility_id, unit_key, day) in grouped
                              if facility_id == fid and unit_key == unit)
                daily = {day: median([sample["value"] for sample in grouped[(fid, unit, day)]])
                         for day in days}
                for target_day in target_days:
                    if (fid, unit, target_day) not in grouped:
                        continue
                    prior = [day for day in days if day < target_day
                             and day >= target_day - timedelta(days=90)]
                    if len(prior) < 4:
                        gaps.append({"facility_id": fid, "date": target_day.isoformat(),
                                     "reason": "fewer_than_4_prior_weekend_days",
                                     "baseline_days": len(prior)})
                        continue
                    base_values = [daily[day] for day in prior]
                    base_median = median(base_values)
                    if base_median <= 0:
                        gaps.append({"facility_id": fid, "date": target_day.isoformat(),
                                     "reason": "non_positive_energy_baseline"})
                        continue
                    mad = median([abs(value - base_median) for value in base_values])
                    robust_limit = 3.5 * 1.4826 * mad
                    percent_limit = 0.20 * abs(base_median)
                    threshold = base_median + max(robust_limit, percent_limit)
                    current = daily[target_day]
                    if current <= threshold:
                        continue
                    current_samples = grouped[(fid, unit, target_day)]
                    representative = min(current_samples, key=lambda row: abs(row["value"] - current))
                    baseline_samples = [sample for day in prior
                        for sample in grouped.get((fid, unit, day), [])]
                    evidence = [{"object_id": sample["id"], "object_hash": sample["object_hash"],
                                 "source_ref": sample["source_ref"], "value": sample["value"],
                                 "local_date": sample["local_date"]}
                                for sample in (current_samples + baseline_samples)]
                    anomalies.append({"facility_id": fid, "facility_name": facility["name"],
                        "date": target_day.isoformat(), "at": representative["at"],
                        "value": current, "unit": unit, "baseline_median": base_median,
                        "baseline_mad": mad, "threshold": threshold,
                        "excess_ratio": (current / base_median) - 1,
                        "baseline_days": len(prior), "sample_count": len(current_samples),
                        "evidence_refs": evidence,
                        "rule": "daily median > prior 90-day weekend median + max(3.5×1.4826×MAD, 20% of median)"})
        # Stable ordering makes equivalent runs reproducible.
        anomalies.sort(key=lambda a: (a["date"], a["facility_id"]))
        unique_gaps, seen = [], set()
        for gap in gaps:
            key = canonical(gap)
            if key not in seen:
                seen.add(key); unique_gaps.append(gap)
        refs = [ref for finding in anomalies for ref in finding["evidence_refs"]]
        return CapabilityResult({"anomalies": anomalies, "analysis_gaps": unique_gaps}, refs)

    def correlate_events(inputs, actor, execution_id):
        events_by_facility = {}
        for event in inputs["operational_events"]:
            for facility_id in event["facility_ids"]:
                events_by_facility.setdefault(facility_id, []).append(event)
        correlations = []
        refs = []
        for anomaly in inputs["anomalies"]:
            anchor = _parse_time(anomaly["at"])
            matched = []
            for event in events_by_facility.get(anomaly["facility_id"], []):
                timestamp = _parse_time(event["at"])
                delta = abs((timestamp - anchor).total_seconds()) / 3600 if timestamp else float("inf")
                if delta <= 24:
                    matched.append({"event_id": event["id"], "event_name": event["name"],
                        "event_type": event["type"], "state": event["state"],
                        "hours_from_reading": round(delta, 2),
                        "relationship": "temporal_proximity_only; causality_not_established",
                        "source_ref": event["source_ref"], "object_hash": event["object_hash"]})
                    refs.append({"object_id": event["id"], "object_hash": event["object_hash"],
                                 "source_ref": event["source_ref"]})
            correlations.append({"facility_id": anomaly["facility_id"],
                "anomaly_date": anomaly["date"], "events": sorted(matched,
                    key=lambda item: (item["hours_from_reading"], item["event_id"]))})
        return CapabilityResult({"correlations": correlations}, refs)

    def assess_actions(inputs, actor, execution_id):
        actions = []
        correlations = {(item["facility_id"], item["anomaly_date"]): item["events"]
                        for item in inputs["correlations"]}
        for anomaly in inputs["anomalies"]:
            related = correlations.get((anomaly["facility_id"], anomaly["date"]), [])
            actions.append({"facility_id": anomaly["facility_id"],
                "date": anomaly["date"], "status": "human_review_recommended",
                "recommendation_hu": "Ellenőrizze a mérőadatot és kérjen helyszíni felülvizsgálatot; automatikus beavatkozás nem történt.",
                "related_event_count": len(related), "evidence_ids": [e["object_id"] for e in anomaly["evidence_refs"]]})
        if inputs["analysis_gaps"]:
            status = "insufficient_evidence" if not actions else "action_recommended_with_coverage_gaps"
        else:
            status = "action_recommended" if actions else "no_action_indicated"
        return CapabilityResult({"action_assessments": actions, "overall_assessment": status}, [])

    def compose_work_product(inputs, actor, execution_id):
        facilities = inputs["facilities"]
        findings = inputs["anomalies"]
        gaps = inputs["analysis_gaps"]
        status = inputs["overall_assessment"]
        lines = ["CITIZEN CORE · HÉTVÉGI ENERGIAÜZEMI VIZSGÁLAT",
            f"Időszak: {inputs['period_from']} – {inputs['period_to']} · helyi idő: Europe/Budapest",
            f"Vizsgált önkormányzati épületek: {len(facilities)}",
            f"Bizonyított kiugrások: {len(findings)} · lefedettségi hiányok: {len(gaps)}",
            ""]
        if findings:
            lines.append("EMBERI FELÜLVIZSGÁLATOT IGÉNYLŐ ESETEK:")
            for item in findings:
                lines.append(f"- {item['facility_name']} · {item['date']}: napi medián "
                    f"{item['value']:g} {item['unit']}, előző hétvégék mediánja "
                    f"{item['baseline_median']:g} {item['unit']}, jelzőküszöb "
                    f"{item['threshold']:g} {item['unit']} ({item['excess_ratio']*100:.1f}% eltérés).")
        elif status == "no_action_indicated":
            lines.append("A lefedett mintában a rögzített szabály szerint nem találtam kiugrást.")
        else:
            lines.append("Nem áll rendelkezésre elegendő bizonyíték ahhoz, hogy a kiugrás hiányát állítsam.")
        if inputs["correlations"]:
            lines.append("\nKAPCSOLÓDÓ ESEMÉNYEK (időbeli közelség, nem bizonyított ok-okozat):")
            for correlation in inputs["correlations"]:
                for event in correlation["events"]:
                    lines.append(f"- {correlation['facility_id']} · {correlation['anomaly_date']}: "
                                 f"{event['event_name']} ({event['hours_from_reading']:g} óra eltérés).")
        if gaps:
            lines.append("\nLEFEDETTSÉGI / ADATMINŐSÉGI HIÁNYOK:")
            for gap in gaps:
                lines.append(f"- {gap.get('facility_id','Hatókör')}: {gap.get('date','')} "
                             f"{gap.get('reason','')} {gap.get('detail','')}")
        if inputs["action_assessments"]:
            lines.append("\nJAVASOLT KÖVETKEZŐ LÉPÉS: emberi ellenőrzés. A rendszer sem üzenetet, sem munkalapot, sem műszaki beavatkozást nem hajtott végre.")
        lines.extend(["", "MÓDSZER: épületenkénti napi hétvégi medián; legalább 4 korábbi hétvégi nap az előző 90 napból; küszöb = baseline medián + max(3.5×1.4826×MAD, 20%).",
            "KORLÁT: ez demonstrációs, robusztus eltérésjelző szabály, nem mérnöki riasztási határérték, oksági bizonyítás vagy hatósági minősítés."])
        evidence_refs = []
        seen = set()
        for item in findings:
            for ref in item["evidence_refs"]:
                key = (ref["object_id"], ref["object_hash"])
                if key not in seen:
                    seen.add(key); evidence_refs.append(ref)
        for correlation in inputs["correlations"]:
            for event in correlation["events"]:
                key = (event["event_id"], event["object_hash"])
                if key not in seen:
                    seen.add(key); evidence_refs.append({"object_id": event["event_id"],
                        "object_hash": event["object_hash"], "source_ref": event["source_ref"]})
        product = {"goal_type": "weekend_energy_review", "status": status,
            "summary_hu": "\n".join(lines), "period": {"from": inputs["period_from"],
            "to": inputs["period_to"], "timezone": "Europe/Budapest"},
            "facility_count": len(facilities), "coverage": inputs["coverage"],
            "findings": findings, "correlations": inputs["correlations"],
            "action_assessments": inputs["action_assessments"], "data_gaps": gaps,
            "evidence_refs": evidence_refs,
            "limitations": ["A hétvége Europe/Budapest helyi idő szerint értendő.",
                "Az események időbeli közelsége nem ok-okozati kapcsolat.",
                "Nincs automatikus riasztás-kiküldés vagy műszaki intézkedés.",
                "A bemenet pontosságát az adatforrás gazdája köteles igazolni."]}
        return CapabilityResult({"work_product": product}, evidence_refs)

    catalog.register(_capability("resolve_facilities", ["tenant_id", "facility_ids"],
        ["facilities", "scope_gaps", "scope_graph_truncated"],
        "Önkormányzati épületek feloldása az Ontology gráfban."), resolve_scope)
    catalog.register(_capability("load_city_evidence", ["tenant_id", "facilities", "scope_gaps",
        "period_from", "period_to", "timezone"],
        ["energy_observations", "operational_events", "coverage", "data_load_gaps",
         "source_graph_truncated"], "Időbélyeges energia- és eseménybizonyíték betöltése."), load_evidence)
    catalog.register(_capability("detect_weekend_energy", ["facilities", "energy_observations",
        "coverage", "data_load_gaps", "period_from", "period_to", "timezone"],
        ["anomalies", "analysis_gaps"], "Előző hétvégi baseline-hoz mért determinisztikus eltérésvizsgálat."),
        detect_weekend_energy)
    catalog.register(_capability("correlate_events", ["anomalies", "operational_events"],
        ["correlations"], "Közeli működési események keresése; okságot nem állít."), correlate_events)
    catalog.register(_capability("assess_actions", ["anomalies", "correlations", "analysis_gaps"],
        ["action_assessments", "overall_assessment"], "Emberi felülvizsgálati igény felmérése; nem hajt végre akciót."), assess_actions)
    catalog.register(_capability("assemble_work_product", ["facilities", "coverage", "anomalies",
        "correlations", "action_assessments", "overall_assessment", "analysis_gaps",
        "period_from", "period_to"], ["work_product"],
        "Bizonyítékokkal és hiányokkal ellátott kész munkatermék összeállítása."), compose_work_product)
    return GoalRuntime(db, catalog)
