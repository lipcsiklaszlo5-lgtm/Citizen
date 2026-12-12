"""Language-agnostic contract validation and module registry.

Contracts are JSON Schemas in ../schemas. This module implements the
subset of JSON Schema the contracts use, with the standard library only,
so the core runs anywhere Python runs and stays portable to Rust later.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

SCHEMA_DIR = Path(__file__).resolve().parent.parent / "schemas"

CONTRACTS = {
    "taskspec": "taskspec.schema.json",
    "operation_contract": "operation_contract.schema.json",
    "event": "event.schema.json",
    "module_manifest": "module_manifest.schema.json",
    "tenant": "tenant.schema.json",
}


class ContractError(ValueError):
    """Raised when a document violates its contract."""


def load_schema(contract: str) -> dict:
    if contract not in CONTRACTS:
        raise ContractError(f"unknown contract: {contract}")
    return json.loads((SCHEMA_DIR / CONTRACTS[contract]).read_text(encoding="utf-8"))


def _check(value, schema: dict, path: str, errors: list[str]) -> None:
    kind = schema.get("type")
    if kind == "object":
        if not isinstance(value, dict):
            errors.append(f"{path}: expected object")
            return
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{path}: missing required '{key}'")
        props = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            for key in value:
                if key not in props:
                    errors.append(f"{path}: unknown property '{key}'")
        for key, subschema in props.items():
            if key in value:
                _check(value[key], subschema, f"{path}.{key}", errors)
    elif kind == "array":
        if not isinstance(value, list):
            errors.append(f"{path}: expected array")
            return
        item_schema = schema.get("items")
        if item_schema:
            for i, item in enumerate(value):
                _check(item, item_schema, f"{path}[{i}]", errors)
    elif kind == "string":
        if not isinstance(value, str):
            errors.append(f"{path}: expected string")
            return
        if len(value) < schema.get("minLength", 0):
            errors.append(f"{path}: shorter than minLength")
        pattern = schema.get("pattern")
        if pattern and not re.search(pattern, value):
            errors.append(f"{path}: does not match pattern {pattern}")
    elif kind == "integer":
        if not isinstance(value, int) or isinstance(value, bool):
            errors.append(f"{path}: expected integer")
            return
        if value < schema.get("minimum", value):
            errors.append(f"{path}: below minimum")
    elif kind == "number":
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            errors.append(f"{path}: expected number")
            return
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{path}: below minimum")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{path}: above maximum")
    elif kind == "boolean":
        if not isinstance(value, bool):
            errors.append(f"{path}: expected boolean")
            return
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: not in enum {schema['enum']}")


def validate(contract: str, document: dict) -> dict:
    """Validate a document against a named contract. Returns it unchanged."""
    errors: list[str] = []
    _check(document, load_schema(contract), contract, errors)
    if errors:
        raise ContractError("; ".join(errors))
    return document


def _parse_version(text: str) -> tuple[int, int, int]:
    parts = text.split(".")
    return int(parts[0]), int(parts[1]), int(parts[2])


def core_compatible(manifest: dict, core_version: str) -> bool:
    """Check a manifest's '>=X.Y.Z <A.B.C' range against the core version."""
    match = re.fullmatch(r">=(\d+\.\d+\.\d+) <(\d+\.\d+\.\d+)", manifest["core_compatibility"])
    if not match:
        return False
    low, high = _parse_version(match.group(1)), _parse_version(match.group(2))
    return low <= _parse_version(core_version) < high


class ModuleRegistry:
    """Registry of module manifests with conflict detection.

    A new client request becomes a new module. The registry refuses
    modules that claim a capability another module already provides,
    or that target an incompatible core version.
    """

    PROVIDE_KINDS = ("object_types", "actions", "operations", "importers", "report_sections")

    def __init__(self, core_version: str):
        self.core_version = core_version
        self.modules: dict[str, dict] = {}
        self._owners: dict[tuple[str, str], str] = {}

    def register(self, manifest: dict) -> dict:
        validate("module_manifest", manifest)
        name = manifest["name"]
        if name in self.modules:
            raise ContractError(f"module already registered: {name}")
        if not core_compatible(manifest, self.core_version):
            raise ContractError(
                f"module {name} requires core {manifest['core_compatibility']}, "
                f"core is {self.core_version}"
            )
        provides = manifest.get("provides", {})
        for kind in self.PROVIDE_KINDS:
            for capability in provides.get(kind, []):
                owner = self._owners.get((kind, capability))
                if owner is not None:
                    raise ContractError(
                        f"conflict: {kind} '{capability}' already provided by {owner}"
                    )
        for kind in self.PROVIDE_KINDS:
            for capability in provides.get(kind, []):
                self._owners[(kind, capability)] = name
        self.modules[name] = manifest
        return manifest

    def owner_of(self, kind: str, capability: str) -> str | None:
        return self._owners.get((kind, capability))
