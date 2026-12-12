"""Ontology + kinetic kernel: objects, links, actions, hash-chained events.

Tenant-agnostic: object types, states, actions and roles come from a
declarative model spec, never from code. Same core serves a municipality
and an SME; only the spec differs.
"""
from __future__ import annotations

import hashlib
import json
import math
import sqlite3
from datetime import datetime, timezone

from .contracts import validate as validate_contract


class Rejected(Exception):
    pass


def canonical(value) -> str:
    # allow_nan=False: NaN/Infinity are not JSON and must never enter
    # the hash-chained log or an object.
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False)


def digest(value) -> str:
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def validate_model(spec: dict) -> dict:
    if not isinstance(spec, dict):
        raise Rejected("model must be an object")
    for key in ("tenant_id", "types", "actions", "roles"):
        if key not in spec:
            raise Rejected(f"model missing {key}")
    types, actions, roles = spec["types"], spec["actions"], spec["roles"]
    if not isinstance(types, dict) or not isinstance(actions, dict) \
            or not isinstance(roles, list) or not roles \
            or len(set(roles)) != len(roles) \
            or not all(isinstance(r, str) and r for r in roles):
        raise Rejected("invalid model structure")
    if not types or not actions:
        raise Rejected("empty model")
    for name, states in types.items():
        if not isinstance(states, list) or not states \
                or len(set(states)) != len(states) \
                or not all(isinstance(x, str) and x for x in states):
            raise Rejected(f"invalid states for {name}")
    for name, action in actions.items():
        if not isinstance(action, dict) or action.get("type") not in types:
            raise Rejected(f"action {name}: unknown type")
        if not isinstance(action.get("from"), list) or not action["from"] \
                or not set(action["from"] + [action.get("to")]) <= set(types[action["type"]]):
            raise Rejected(f"action {name}: invalid transition")
        if not action.get("roles") or not set(action["roles"]) <= set(roles):
            raise Rejected(f"action {name}: invalid roles")
    relations = spec.get("relations")
    if relations is not None and (not isinstance(relations, list)
                                  or len(set(relations)) != len(relations)):
        raise Rejected("invalid relations")
    return spec


def _validate_props(props: dict) -> None:
    if not isinstance(props, dict):
        raise Rejected("props must be an object")
    try:
        canonical(props)
    except (TypeError, ValueError) as error:
        raise Rejected(f"props are not valid JSON data: {error}")
    lat, lon = props.get("lat"), props.get("lon")
    if (lat is None) != (lon is None):
        raise Rejected("lat and lon must be given together")
    if lat is not None:
        for value, limit, name in ((lat, 90, "lat"), (lon, 180, "lon")):
            if isinstance(value, bool) or not isinstance(value, (int, float)) \
                    or not math.isfinite(value) or abs(value) > limit:
                raise Rejected(f"invalid {name}: {value!r}")


class _WriteTransaction:
    def __init__(self, db):
        self.db = db

    def __enter__(self):
        return self.db

    def __exit__(self, exc_type, *_):
        self.db.execute("ROLLBACK" if exc_type else "COMMIT")
        return False


class Kernel:
    def __init__(self, spec: dict, path: str = ":memory:"):
        self.spec = validate_model(spec)
        self.tenant_id = spec["tenant_id"]
        # isolation_level=None + BEGIN IMMEDIATE on writes serializes
        # concurrent writers, so two processes can never read the same
        # last hash and fork the chain.
        self.db = sqlite3.connect(path, isolation_level=None,
                                  check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS objects(
              id TEXT PRIMARY KEY, type TEXT, state TEXT, props TEXT);
            CREATE TABLE IF NOT EXISTS links(
              src TEXT, rel TEXT, dst TEXT, PRIMARY KEY(src, rel, dst));
            CREATE TABLE IF NOT EXISTS events(
              seq INTEGER PRIMARY KEY, tenant_id TEXT, type TEXT, actor_id TEXT,
              timestamp TEXT, payload TEXT, prev_hash TEXT, hash TEXT);
            """
        )
        tenants = {r[0] for r in self.db.execute(
            "SELECT DISTINCT tenant_id FROM events")}
        if tenants and tenants != {self.tenant_id}:
            raise Rejected(
                f"database belongs to tenant {sorted(tenants)}, "
                f"not {self.tenant_id}")
        if self.db.execute("SELECT 1 FROM objects LIMIT 1").fetchone() and \
                not self.db.execute("SELECT 1 FROM events LIMIT 1").fetchone():
            raise Rejected("objects without an event log: corrupt database")

    def _write(self):
        self.db.execute("BEGIN IMMEDIATE")
        return _WriteTransaction(self.db)

    def _check_actor(self, actor: dict) -> None:
        if not isinstance(actor, dict) or not actor.get("id"):
            raise Rejected("actor needs an id")
        if actor.get("role") not in self.spec["roles"]:
            raise Rejected(f"unknown role {actor.get('role')}")

    # --- event log -----------------------------------------------------
    def _append(self, event_type: str, actor_id: str, payload: dict) -> dict:
        last = self.db.execute(
            "SELECT seq, hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
        seq = last["seq"] + 1 if last else 1
        prev = last["hash"] if last else "0" * 64
        event = {
            "schema_version": 1, "seq": seq, "tenant_id": self.tenant_id,
            "type": event_type, "actor_id": actor_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "payload": payload, "prev_hash": prev,
        }
        event["hash"] = digest(event)
        validate_contract("event", event)
        self.db.execute(
            "INSERT INTO events VALUES (?,?,?,?,?,?,?,?)",
            (seq, self.tenant_id, event_type, actor_id, event["timestamp"],
             canonical(payload), prev, event["hash"]))
        return event

    def verify_chain(self) -> bool:
        prev = "0" * 64
        expected_seq = 1
        for row in self.db.execute("SELECT * FROM events ORDER BY seq"):
            if row["seq"] != expected_seq or row["tenant_id"] != self.tenant_id:
                return False
            expected_seq += 1
            event = {"schema_version": 1, "seq": row["seq"],
                     "tenant_id": row["tenant_id"], "type": row["type"],
                     "actor_id": row["actor_id"], "timestamp": row["timestamp"],
                     "payload": json.loads(row["payload"]), "prev_hash": row["prev_hash"]}
            if row["prev_hash"] != prev or digest(event) != row["hash"]:
                return False
            prev = row["hash"]
        return True

    def events(self) -> list[dict]:
        return [dict(r) | {"payload": json.loads(r["payload"])}
                for r in self.db.execute("SELECT * FROM events ORDER BY seq")]

    # --- objects and links ---------------------------------------------
    def create_object(self, actor: dict, object_id: str, type_: str,
                      state: str, props: dict | None = None) -> dict:
        if type_ not in self.spec["types"]:
            raise Rejected(f"unknown type {type_}")
        if state not in self.spec["types"][type_]:
            raise Rejected(f"invalid state {state} for {type_}")
        self._check_actor(actor)
        _validate_props(props or {})
        with self._write():
            if self.db.execute("SELECT 1 FROM objects WHERE id=?", (object_id,)).fetchone():
                raise Rejected(f"object exists {object_id}")
            self.db.execute("INSERT INTO objects VALUES (?,?,?,?)",
                            (object_id, type_, state, canonical(props or {})))
            self._append("object.created", actor["id"],
                         {"id": object_id, "type": type_, "state": state, "props": props or {}})
        return self.get_object(object_id)

    def get_object(self, object_id: str) -> dict:
        row = self.db.execute("SELECT * FROM objects WHERE id=?", (object_id,)).fetchone()
        if not row:
            raise Rejected(f"unknown object {object_id}")
        return {"id": row["id"], "type": row["type"], "state": row["state"],
                "props": json.loads(row["props"])}

    def list_objects(self, type_: str | None = None) -> list[dict]:
        rows = self.db.execute(
            "SELECT id FROM objects" + (" WHERE type=?" if type_ else ""),
            (type_,) if type_ else ())
        return [self.get_object(r["id"]) for r in rows]

    def link(self, actor: dict, src: str, rel: str, dst: str) -> None:
        allowed = self.spec.get("relations")
        if allowed is not None and rel not in allowed:
            raise Rejected(f"unknown relation {rel}")
        self._check_actor(actor)
        self.get_object(src); self.get_object(dst)
        with self._write():
            exists = self.db.execute(
                "SELECT 1 FROM links WHERE src=? AND rel=? AND dst=?",
                (src, rel, dst)).fetchone()
            if exists:
                return  # idempotent: no duplicate link, no duplicate event
            self.db.execute("INSERT INTO links VALUES (?,?,?)", (src, rel, dst))
            self._append("link.created", actor["id"], {"src": src, "rel": rel, "dst": dst})

    def links(self, src: str | None = None) -> list[dict]:
        rows = self.db.execute(
            "SELECT * FROM links" + (" WHERE src=?" if src else ""),
            (src,) if src else ())
        return [dict(r) for r in rows]

    # --- kinetic actions -------------------------------------------------
    def apply(self, actor: dict, action_name: str, object_id: str,
              payload: dict | None = None) -> dict:
        action = self.spec["actions"].get(action_name)
        if action is None:
            raise Rejected(f"unknown action {action_name}")
        if actor.get("role") not in action["roles"]:
            raise Rejected(f"role {actor.get('role')} may not {action_name}")
        obj = self.get_object(object_id)
        if obj["type"] != action["type"]:
            raise Rejected(f"action {action_name} does not apply to {obj['type']}")
        if obj["state"] not in action["from"]:
            raise Rejected(f"cannot {action_name} from state {obj['state']}")
        self._check_actor(actor)
        for field in action.get("required", []):
            value = (payload or {}).get(field)
            # Presence, not truthiness: 0 and False are real values
            # (a meter can legitimately read zero).
            if value is None or (isinstance(value, str) and not value.strip()):
                raise Rejected(f"action {action_name} requires {field}")
        try:
            canonical(payload or {})
        except (TypeError, ValueError) as error:
            raise Rejected(f"payload is not valid JSON data: {error}")
        with self._write():
            self.db.execute("UPDATE objects SET state=? WHERE id=?",
                            (action["to"], object_id))
            self._append(f"action.{action_name}", actor["id"],
                         {"object": object_id, "from": obj["state"],
                          "to": action["to"], "payload": payload or {}})
        return self.get_object(object_id)

    # --- time travel -----------------------------------------------------
    def state_at(self, seq: int) -> dict:
        """Replay events up to seq; return object states at that point."""
        states: dict[str, dict] = {}
        for event in self.events():
            if event["seq"] > seq:
                break
            p = event["payload"]
            if event["type"] == "object.created":
                states[p["id"]] = {"type": p["type"], "state": p["state"]}
            elif event["type"].startswith("action."):
                if p["object"] in states:
                    states[p["object"]]["state"] = p["to"]
        return states

    def geojson(self) -> dict:
        features = []
        for obj in self.list_objects():
            lat, lon = obj["props"].get("lat"), obj["props"].get("lon")
            if lat is None or lon is None:
                continue
            features.append({
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [lon, lat]},
                "properties": {"id": obj["id"], "type": obj["type"],
                               "state": obj["state"], "name": obj["props"].get("name")},
            })
        return {"type": "FeatureCollection", "features": features}
