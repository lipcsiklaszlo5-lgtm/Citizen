"""Deterministic Task Engine: OperationContracts, DAG planning, staged edits.

The engine never guesses. Missing prerequisites that no operation can
provide become a precise Hungarian clarification question. Mutating
operations produce a staged proposal; nothing is written without an
explicit human approval.
"""
from __future__ import annotations

import hashlib
import json
import secrets

from .contracts import validate

_PERMISSION_LEVEL = {"read": 0, "write": 1, "admin": 2}


def _actor_level(actor: dict) -> int:
    permission = actor.get("permission")
    if permission in _PERMISSION_LEVEL:
        return _PERMISSION_LEVEL[permission]
    return 2 if actor.get("role") == "rendszergazda" else 1


def _fingerprint(context: dict) -> str:
    try:
        canonical = json.dumps(context, sort_keys=True, ensure_ascii=False,
                               default=repr)
    except (TypeError, ValueError):
        canonical = repr(sorted(context.items()))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class ClarificationNeeded(Exception):
    def __init__(self, question_hu: str):
        super().__init__(question_hu)
        self.question_hu = question_hu


class TaskEngine:
    def __init__(self):
        self.operations: dict[str, dict] = {}
        self.handlers: dict[str, callable] = {}
        self._providers: dict[str, str] = {}
        self._staged: dict[str, dict] = {}

    def register(self, contract: dict, handler: callable) -> None:
        validate("operation_contract", contract)
        name = contract["name"]
        if name in self.operations:
            raise ValueError(f"operation already registered: {name}")
        for provided in contract["provides"]:
            owner = self._providers.get(provided)
            if owner is not None and owner != name:
                raise ValueError(
                    f"'{provided}' already provided by {owner}; "
                    "refusing ambiguous provider")
        self.operations[name] = contract
        self.handlers[name] = handler
        for provided in contract["provides"]:
            self._providers[provided] = name

    def plan(self, goal_operation: str, available: set[str]) -> list[str]:
        """Resolve prerequisites depth-first; return execution order."""
        if goal_operation not in self.operations:
            raise ClarificationNeeded(
                f"Nem ismerem ezt a műveletet: {goal_operation}. "
                "Pontosítanád, mit szeretnél?")
        order: list[str] = []
        visiting: set[str] = set()

        def visit(name: str):
            if name in order:
                return
            if name in visiting:
                raise ClarificationNeeded("Körkörös függőséget találtam a tervben.")
            visiting.add(name)
            for requirement in self.operations[name]["requires"]:
                if requirement in available:
                    continue
                provider = self._providers.get(requirement)
                if provider is None:
                    raise ClarificationNeeded(
                        f"Hiányzik egy előfeltétel: {requirement}. "
                        "Megadnád, vagy válasszak alapértelmezést?")
                visit(provider)
            visiting.discard(name)
            order.append(name)

        visit(goal_operation)
        return order

    def execute(self, goal_operation: str, context: dict, actor: dict) -> dict:
        available = set(context.keys())
        steps = self.plan(goal_operation, available)
        checkpoints = []
        for name in steps:
            contract = self.operations[name]
            if _actor_level(actor) < _PERMISSION_LEVEL[contract["permission"]]:
                raise ClarificationNeeded(
                    f"Ehhez a lépéshez ({name}) nincs jogosultságod "
                    f"({contract['permission']} kell).")
            if contract["mutates"]:
                # The proposal is registered server-side, bound to this
                # exact context, and single-use. A fabricated or replayed
                # approval dict can never execute a mutation.
                proposal_id = secrets.token_hex(16)
                self._staged[proposal_id] = {
                    "operation": name,
                    "context_fingerprint": _fingerprint(context),
                    "staged_by": actor.get("id")}
                proposal = {
                    "staged": True, "operation": name,
                    "proposal_id": proposal_id,
                    "summary_hu": contract.get("description", name),
                    "context_keys": sorted(context.keys()),
                    "approval_required": True}
                checkpoints.append({"step": name, "status": "staged"})
                return {"status": "awaiting_approval", "proposal": proposal,
                        "checkpoints": checkpoints, "context": context}
            result = self.handlers[name](context, actor)
            if isinstance(result, dict):
                context.update(result)
            checkpoints.append({"step": name, "status": "done"})
        return {"status": "done", "checkpoints": checkpoints, "context": context}

    def approve_and_execute(self, proposal: dict, context: dict, actor: dict) -> dict:
        proposal_id = proposal.get("proposal_id")
        staged = self._staged.get(proposal_id)
        if staged is None or staged["operation"] != proposal.get("operation"):
            raise ClarificationNeeded(
                "Ez a jóváhagyás nem érvényes vagy már felhasználták. "
                "Kérj új jóváhagyó kártyát.")
        if staged["context_fingerprint"] != _fingerprint(context):
            raise ClarificationNeeded(
                "Az adatok megváltoztak a jóváhagyó kártya kiállítása óta. "
                "Nézd át újra, és kérj új kártyát.")
        name = staged["operation"]
        contract = self.operations[name]
        if not contract["mutates"]:
            raise ValueError("proposal is not a mutating operation")
        if _actor_level(actor) < _PERMISSION_LEVEL[contract["permission"]]:
            raise ClarificationNeeded(
                f"Ehhez a lépéshez ({name}) nincs jogosultságod "
                f"({contract['permission']} kell).")
        del self._staged[proposal_id]  # single-use, even if handler fails
        result = self.handlers[name](context, actor)
        if isinstance(result, dict):
            context.update(result)
        return {"status": "done", "operation": name, "context": context}
