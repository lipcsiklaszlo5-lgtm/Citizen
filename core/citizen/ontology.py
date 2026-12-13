"""CIVITAS: reusable, evidence-first ontology contracts for operational twins.

The ontology is deliberately separate from storage and inference. It validates
object types, typed relationships, provenance and graph integrity so domain
packs (city, logistics, industrial park) share one operational vocabulary.
Standard library only; it never executes actions or infers identity.
"""
from __future__ import annotations

import json
import math
import re
from datetime import datetime

from .kernel import Rejected, canonical

_ID = re.compile(r"^[a-z][a-z0-9_.-]{1,127}$")
_TYPE = re.compile(r"^[A-Z][A-Za-z0-9]{0,63}$")


def _keys(value, required, allowed, label):
    if not isinstance(value, dict) or not set(required) <= set(value) \
            or not set(value) <= set(allowed):
        raise Rejected(f"invalid {label} fields")


def _utc(value, label):
    if not isinstance(value, str) or not value:
        raise Rejected(f"{label} must be an ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise Rejected(f"invalid {label}") from error
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise Rejected(f"{label} must include a timezone")
    return parsed


def validate_ontology(spec: dict) -> dict:
    """Validate a portable CIVITAS ontology definition.

    Type entries have optional parent types, allowed states, and property
    definitions. Relationships have explicit source/target type sets and
    optional cardinality limits. Parent properties are inherited.
    """
    _keys(spec, {"ontology_id", "version", "domains", "types", "relationships"},
          {"ontology_id", "version", "domains", "types", "relationships", "metadata"},
          "ontology")
    if not isinstance(spec["ontology_id"], str) or not _ID.fullmatch(spec["ontology_id"]):
        raise Rejected("invalid ontology_id")
    if not isinstance(spec["version"], str) or not re.fullmatch(r"\d+\.\d+\.\d+", spec["version"]):
        raise Rejected("version must be semantic x.y.z")
    domains, types, rels = spec["domains"], spec["types"], spec["relationships"]
    if not isinstance(domains, dict) or not domains or not isinstance(types, dict) or not types \
            or not isinstance(rels, dict):
        raise Rejected("domains, types and relationships must be non-empty objects")
    for domain, definition in domains.items():
        if not _ID.fullmatch(domain) or not isinstance(definition, dict) \
                or not isinstance(definition.get("label_hu"), str) or not definition["label_hu"].strip():
            raise Rejected(f"invalid domain {domain}")
    for name, definition in types.items():
        _keys(definition, {"domain", "label_hu", "properties"},
              {"domain", "label_hu", "properties", "extends", "states"}, f"type {name}")
        if not _TYPE.fullmatch(name) or definition["domain"] not in domains \
                or not isinstance(definition["label_hu"], str) or not definition["label_hu"].strip():
            raise Rejected(f"invalid type {name}")
        props = definition["properties"]
        if not isinstance(props, dict):
            raise Rejected(f"invalid properties for {name}")
        for prop, rule in props.items():
            if not _ID.fullmatch(prop):
                raise Rejected(f"invalid property name {prop}")
            _keys(rule, {"kind"}, {"kind", "required", "unit", "enum", "description_hu", "sensitive"},
                  f"property {name}.{prop}")
            if rule["kind"] not in {"string", "number", "integer", "boolean", "object", "array"}:
                raise Rejected(f"invalid property kind {name}.{prop}")
            if "required" in rule and type(rule["required"]) is not bool:
                raise Rejected(f"required must be boolean: {name}.{prop}")
            if "sensitive" in rule and type(rule["sensitive"]) is not bool:
                raise Rejected(f"sensitive must be boolean: {name}.{prop}")
            if "enum" in rule and (not isinstance(rule["enum"], list) or not rule["enum"]
                                   or len(set(map(canonical, rule["enum"]))) != len(rule["enum"])):
                raise Rejected(f"invalid enum: {name}.{prop}")
        states = definition.get("states", [])
        if not isinstance(states, list) or len(set(states)) != len(states) \
                or not all(isinstance(s, str) and s for s in states):
            raise Rejected(f"invalid states for {name}")
        parent = definition.get("extends")
        if parent is not None and parent not in types:
            raise Rejected(f"unknown parent type for {name}")
    resolved = {}
    visiting = set()

    def resolve(name):
        if name in resolved:
            return resolved[name]
        if name in visiting:
            raise Rejected(f"inheritance cycle at {name}")
        visiting.add(name)
        item = types[name]
        result = dict(resolve(item["extends"])) if item.get("extends") else {}
        for prop, rule in item["properties"].items():
            if prop in result and result[prop] != rule:
                raise Rejected(f"incompatible inherited property {name}.{prop}")
            result[prop] = rule
        visiting.remove(name)
        resolved[name] = result
        return result

    for name in types:
        resolve(name)
    for name, definition in rels.items():
        if not _ID.fullmatch(name):
            raise Rejected(f"invalid relationship name {name}")
        _keys(definition, {"label_hu", "source", "target"},
              {"label_hu", "source", "target", "min_per_source", "max_per_source",
               "min_per_target", "max_per_target"}, f"relationship {name}")
        if not isinstance(definition["label_hu"], str) or not definition["label_hu"].strip():
            raise Rejected(f"invalid relationship label {name}")
        for endpoint in ("source", "target"):
            allowed = definition[endpoint]
            if not isinstance(allowed, list) or not allowed or len(set(allowed)) != len(allowed) \
                    or not set(allowed) <= set(types):
                raise Rejected(f"invalid {endpoint} types for relationship {name}")
        for key in ("min_per_source", "max_per_source", "min_per_target", "max_per_target"):
            if key in definition and (type(definition[key]) is not int or definition[key] < 0):
                raise Rejected(f"invalid cardinality {name}.{key}")
        for side in ("source", "target"):
            minimum, maximum = definition.get(f"min_per_{side}"), definition.get(f"max_per_{side}")
            if minimum is not None and maximum is not None and minimum > maximum:
                raise Rejected(f"inconsistent cardinality for {name}")
    try:
        canonical(spec)
    except (TypeError, ValueError) as error:
        raise Rejected("ontology must be finite JSON data") from error
    return spec


def _finite_number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _check_value(value, rule, label):
    kind = rule["kind"]
    valid = {
        "string": lambda x: isinstance(x, str),
        "number": _finite_number,
        "integer": lambda x: type(x) is int,
        "boolean": lambda x: type(x) is bool,
        "object": lambda x: isinstance(x, dict),
        "array": lambda x: isinstance(x, list),
    }[kind](value)
    if not valid:
        raise Rejected(f"{label} must be {kind}")
    if "enum" in rule and value not in rule["enum"]:
        raise Rejected(f"{label} is outside its controlled vocabulary")
    try:
        canonical(value)
    except (TypeError, ValueError) as error:
        raise Rejected(f"{label} must be finite JSON data") from error


def validate_graph(spec: dict, graph: dict) -> dict:
    """Validate an object/relationship graph and its bitemporal evidence.

    Every object carries source/observation metadata. valid_time describes
    when the assertion is true in the world; observed_at records when the
    platform learned it. This separates late-arriving facts from event time.
    """
    validate_ontology(spec)
    _keys(graph, {"objects", "relationships"}, {"objects", "relationships"}, "graph")
    if not isinstance(graph["objects"], list) or not isinstance(graph["relationships"], list):
        raise Rejected("graph objects and relationships must be lists")
    types = spec["types"]
    props_by_type, states_by_type = {}, {}
    for name in types:
        chain = []
        current = name
        while current:
            chain.append(types[current])
            current = types[current].get("extends")
        merged, inherited_states = {}, []
        for entry in reversed(chain):
            merged.update(entry["properties"])
            if entry.get("states"):
                inherited_states = entry["states"]
        props_by_type[name] = merged
        states_by_type[name] = inherited_states
    objects = {}
    for obj in graph["objects"]:
        _keys(obj, {"id", "type", "props", "provenance"},
              {"id", "type", "state", "props", "provenance", "classification"}, "object")
        if obj.get("classification", "internal") not in {
                "public", "internal", "finance_restricted",
                "security_confidential", "pii_masked"}:
            raise Rejected("invalid object classification")
        if not isinstance(obj["id"], str) or not _ID.fullmatch(obj["id"]) or obj["id"] in objects:
            raise Rejected("invalid or duplicate object id")
        type_name = obj["type"]
        if type_name not in types:
            raise Rejected(f"unknown object type {type_name}")
        if "state" in obj and obj["state"] not in states_by_type[type_name]:
            raise Rejected(f"invalid state for {obj['id']}")
        props = obj["props"]
        if not isinstance(props, dict) or not set(props) <= set(props_by_type[type_name]):
            raise Rejected(f"unknown or invalid properties for {obj['id']}")
        for key, rule in props_by_type[type_name].items():
            if rule.get("required") and (key not in props or props[key] is None or props[key] == ""):
                raise Rejected(f"missing required property {obj['id']}.{key}")
            if key in props:
                _check_value(props[key], rule, f"{obj['id']}.{key}")
        provenance = obj["provenance"]
        _keys(provenance, {"source_ref", "observed_at", "valid_time", "confidence", "verification"},
              {"source_ref", "observed_at", "valid_time", "confidence", "verification", "lineage"},
              f"provenance for {obj['id']}")
        if not isinstance(provenance["source_ref"], str) or not provenance["source_ref"].strip():
            raise Rejected(f"missing source reference for {obj['id']}")
        observed = _utc(provenance["observed_at"], "observed_at")
        valid_time = provenance["valid_time"]
        _keys(valid_time, {"from", "to"}, {"from", "to"}, f"valid_time for {obj['id']}")
        start = _utc(valid_time["from"], "valid_time.from")
        end = _utc(valid_time["to"], "valid_time.to") if valid_time["to"] is not None else None
        if end is not None and end < start:
            raise Rejected(f"valid_time ends before it starts for {obj['id']}")
        if not _finite_number(provenance["confidence"]) or not 0 <= provenance["confidence"] <= 1:
            raise Rejected(f"invalid confidence for {obj['id']}")
        if provenance["verification"] not in {"unverified", "observed", "derived", "assumption", "human_verified"}:
            raise Rejected(f"invalid verification status for {obj['id']}")
        if "lineage" in provenance and (not isinstance(provenance["lineage"], list)
                                        or not all(isinstance(x, str) and x for x in provenance["lineage"])):
            raise Rejected(f"invalid lineage for {obj['id']}")
        if observed is None:  # keeps the timestamp parse explicit for static analyzers
            raise Rejected("invalid observed_at")
        objects[obj["id"]] = obj
    relspecs = spec["relationships"]
    edges, counts_source, counts_target = set(), {}, {}
    for edge in graph["relationships"]:
        _keys(edge, {"source", "type", "target"}, {"source", "type", "target", "props"}, "relationship instance")
        rel, src, dst = edge["type"], edge["source"], edge["target"]
        if rel not in relspecs:
            raise Rejected(f"unknown relationship {rel}")
        if src not in objects or dst not in objects:
            raise Rejected("dangling relationship endpoint")
        rule = relspecs[rel]
        if objects[src]["type"] not in rule["source"] or objects[dst]["type"] not in rule["target"]:
            raise Rejected(f"invalid endpoint types for {rel}")
        identity = (src, rel, dst)
        if identity in edges:
            raise Rejected(f"duplicate relationship {rel}")
        edges.add(identity)
        if "props" in edge:
            if not isinstance(edge["props"], dict):
                raise Rejected("relationship props must be an object")
            try:
                canonical(edge["props"])
            except (TypeError, ValueError) as error:
                raise Rejected("relationship props must be finite JSON data") from error
        counts_source[(src, rel)] = counts_source.get((src, rel), 0) + 1
        counts_target[(dst, rel)] = counts_target.get((dst, rel), 0) + 1
    for rel, rule in relspecs.items():
        for obj in objects.values():
            if obj["type"] in rule["source"]:
                count = counts_source.get((obj["id"], rel), 0)
                if count < rule.get("min_per_source", 0) or count > rule.get("max_per_source", math.inf):
                    raise Rejected(f"source cardinality violation: {obj['id']} {rel}")
            if obj["type"] in rule["target"]:
                count = counts_target.get((obj["id"], rel), 0)
                if count < rule.get("min_per_target", 0) or count > rule.get("max_per_target", math.inf):
                    raise Rejected(f"target cardinality violation: {obj['id']} {rel}")
    return {"objects": len(objects), "relationships": len(edges),
            "types": sorted({o["type"] for o in objects.values()}),
            "domains": sorted({types[o["type"]]["domain"] for o in objects.values()}),
            "evidence_coverage": 1.0 if objects else 0.0}
