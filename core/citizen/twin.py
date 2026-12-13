"""Persistent, tenant-scoped operational twin graph and source ingestion.

SQLite is the local deployment adapter, not a claim of hyperscale. Every
write is transactional and enters a per-tenant SHA-256 audit chain. External
sources submit the same validated graph contract; no source can overwrite an
object owned by another source. Read authorization and field redaction are
applied before graph results leave this module.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import sqlite3
import threading
import time
from datetime import datetime, timezone

from .kernel import Rejected, canonical, digest
from .ontology import validate_graph, validate_ontology
from .security_markings import filter_records

_WRITE_ROLES = {"polgarmester", "rendszergazda", "ugyvezeto", "intezmenyvezeto"}
_SENSITIVE_ROLES = {"polgarmester", "rendszergazda", "ugyvezeto"}
_SOURCE_ID = re.compile(r"^[a-z][a-z0-9_.-]{1,63}$")


class TwinStore:
    def __init__(self, db: sqlite3.Connection, spec: dict):
        self.db = db
        self.db.row_factory = sqlite3.Row
        self.spec = validate_ontology(spec)
        self._lock = threading.RLock()
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS twin_objects(
          tenant_id TEXT NOT NULL, id TEXT NOT NULL, type TEXT NOT NULL,
          state TEXT, props TEXT NOT NULL, provenance TEXT NOT NULL,
          classification TEXT NOT NULL, source_id TEXT NOT NULL,
          updated_at TEXT NOT NULL, PRIMARY KEY(tenant_id,id));
        CREATE INDEX IF NOT EXISTS idx_twin_objects_type
          ON twin_objects(tenant_id,type);
        CREATE TABLE IF NOT EXISTS twin_edges(
          tenant_id TEXT NOT NULL, source TEXT NOT NULL, rel TEXT NOT NULL,
          target TEXT NOT NULL, props TEXT NOT NULL, source_id TEXT NOT NULL,
          PRIMARY KEY(tenant_id,source,rel,target));
        CREATE TABLE IF NOT EXISTS twin_batches(
          tenant_id TEXT NOT NULL, batch_id TEXT NOT NULL, source_id TEXT NOT NULL,
          payload TEXT NOT NULL, created_at TEXT NOT NULL,
          PRIMARY KEY(tenant_id,batch_id));
        CREATE INDEX IF NOT EXISTS idx_twin_edges_source
          ON twin_edges(tenant_id,source);
        CREATE TABLE IF NOT EXISTS twin_audit(
          tenant_id TEXT NOT NULL, seq INTEGER NOT NULL, actor TEXT NOT NULL,
          action TEXT NOT NULL, entity_id TEXT NOT NULL, payload TEXT NOT NULL,
          prev_hash TEXT NOT NULL, hash TEXT NOT NULL, created_at TEXT,
          PRIMARY KEY(tenant_id,seq));
        CREATE TABLE IF NOT EXISTS twin_sources(
          tenant_id TEXT NOT NULL, source_id TEXT NOT NULL, source_kind TEXT NOT NULL,
          status TEXT NOT NULL, last_success_at TEXT, last_error TEXT,
          last_batch_id TEXT, object_count INTEGER NOT NULL DEFAULT 0,
          edge_count INTEGER NOT NULL DEFAULT 0,
          PRIMARY KEY(tenant_id,source_id));
        CREATE TABLE IF NOT EXISTS twin_connector_nonces(
          tenant_id TEXT NOT NULL, source_id TEXT NOT NULL, nonce TEXT NOT NULL,
          expires_at INTEGER NOT NULL, PRIMARY KEY(tenant_id,source_id,nonce));
        """)
        columns = {row[1] for row in self.db.execute("PRAGMA table_info(twin_audit)")}
        if "created_at" not in columns:
            self.db.execute("ALTER TABLE twin_audit ADD COLUMN created_at TEXT")

    @staticmethod
    def _authorize_write(actor):
        if not isinstance(actor, dict) or actor.get("role") not in _WRITE_ROLES:
            raise Rejected("ontology write permission required")

    @staticmethod
    def _valid_source(source_id):
        if not isinstance(source_id, str) or not _SOURCE_ID.fullmatch(source_id):
            raise Rejected("invalid source id")

    def _append_audit(self, tenant, actor_id, action, entity_id, payload):
        last = self.db.execute(
            "SELECT seq,hash FROM twin_audit WHERE tenant_id=? ORDER BY seq DESC LIMIT 1",
            (tenant,)).fetchone()
        seq, previous = (last[0] + 1, last[1]) if last else (1, "0" * 64)
        created_at = datetime.now(timezone.utc).isoformat()
        event = {"tenant_id": tenant, "seq": seq, "actor": actor_id,
                 "action": action, "entity_id": entity_id, "payload": payload,
                 "prev_hash": previous, "created_at": created_at}
        event_hash = digest(event)
        self.db.execute("""INSERT INTO twin_audit
            (tenant_id,seq,actor,action,entity_id,payload,prev_hash,hash,created_at)
            VALUES (?,?,?,?,?,?,?,?,?)""",
            (tenant, seq, actor_id, action, entity_id, canonical(payload),
             previous, event_hash, created_at))
        return event_hash

    def put_graph(self, tenant: str, actor: dict, source_id: str,
                  source_kind: str, graph: dict) -> dict:
        """Validate and atomically upsert a source-owned subgraph."""
        self._authorize_write(actor)
        self._valid_source(source_id)
        if not isinstance(tenant, str) or not tenant:
            raise Rejected("tenant scope required")
        if source_kind not in {"manual", "gis", "iot", "tms", "mes", "tenant_config"}:
            raise Rejected("unsupported source kind")
        if not isinstance(graph, dict) or not isinstance(graph.get("objects"), list) \
                or not isinstance(graph.get("relationships"), list):
            raise Rejected("graph objects and relationships must be lists")
        if not graph["objects"] and not graph["relationships"]:
            raise Rejected("empty graph batch")
        if any(not isinstance(obj, dict) or not isinstance(obj.get("id"), str)
               for obj in graph["objects"]):
            raise Rejected("graph object ids must be strings")
        if any(not isinstance(edge, dict) or not isinstance(edge.get("source"), str)
               or not isinstance(edge.get("target"), str) for edge in graph["relationships"]):
            raise Rejected("relationship endpoints must be strings")
        incoming_ids = {obj.get("id") for obj in graph["objects"]}
        external_ids = ({edge.get("source") for edge in graph.get("relationships", [])} |
                        {edge.get("target") for edge in graph.get("relationships", [])}) - incoming_ids
        external_objects = []
        for object_id in sorted(external_ids):
            row = self.db.execute(
                "SELECT id,type,state,props,provenance,classification,source_id,updated_at "
                "FROM twin_objects WHERE tenant_id=? AND id=?", (tenant, object_id)).fetchone()
            if row is None:
                raise Rejected("dangling relationship endpoint")
            external = {"id": row["id"], "type": row["type"],
                        "props": json.loads(row["props"]),
                        "provenance": json.loads(row["provenance"]),
                        "classification": row["classification"]}
            if row["state"] is not None:
                external["state"] = row["state"]
            external_objects.append(external)
        validate_graph(self.spec, {"objects": graph.get("objects", []) + external_objects,
                                   "relationships": graph.get("relationships", [])})
        summary = {"objects": len(graph.get("objects", [])),
                   "relationships": len(graph.get("relationships", [])),
                   "types": sorted({obj["type"] for obj in graph.get("objects", [])}),
                   "domains": sorted({self.spec["types"][obj["type"]]["domain"]
                                      for obj in graph.get("objects", [])}),
                   "evidence_coverage": 1.0}
        now = datetime.now(timezone.utc).isoformat()
        batch_id = digest([tenant, source_id, graph])
        with self._lock, self.db:
            for obj in graph["objects"]:
                existing = self.db.execute(
                    "SELECT source_id,type FROM twin_objects WHERE tenant_id=? AND id=?",
                    (tenant, obj["id"])).fetchone()
                if existing and existing["source_id"] != source_id:
                    raise Rejected("object belongs to a different source")
                if existing and existing["type"] != obj["type"]:
                    raise Rejected("an object type is immutable; use a new stable id")
            for edge in graph["relationships"]:
                existing = self.db.execute(
                    "SELECT source_id FROM twin_edges WHERE tenant_id=? AND source=? AND rel=? AND target=?",
                    (tenant, edge["source"], edge["type"], edge["target"])).fetchone()
                if existing and existing[0] != source_id:
                    raise Rejected("relationship belongs to a different source")
            self.db.execute("INSERT OR IGNORE INTO twin_batches VALUES (?,?,?,?,?)",
                (tenant, batch_id, source_id, canonical(graph), now))
            for obj in graph["objects"]:
                classification = obj.get("classification", "internal")
                if classification not in {"public", "internal", "finance_restricted",
                                          "security_confidential", "pii_masked"}:
                    raise Rejected("invalid data classification")
                self.db.execute("""INSERT INTO twin_objects
                    (tenant_id,id,type,state,props,provenance,classification,source_id,updated_at)
                    VALUES (?,?,?,?,?,?,?,?,?)
                    ON CONFLICT(tenant_id,id) DO UPDATE SET
                    type=excluded.type,state=excluded.state,props=excluded.props,
                    provenance=excluded.provenance,classification=excluded.classification,
                    updated_at=excluded.updated_at""",
                    (tenant, obj["id"], obj["type"], obj.get("state"),
                     canonical(obj["props"]), canonical(obj["provenance"]),
                     classification, source_id, now))
            for edge in graph["relationships"]:
                self.db.execute("""INSERT INTO twin_edges
                    (tenant_id,source,rel,target,props,source_id) VALUES (?,?,?,?,?,?)
                    ON CONFLICT(tenant_id,source,rel,target) DO UPDATE SET
                    props=excluded.props""",
                    (tenant, edge["source"], edge["type"], edge["target"],
                     canonical(edge.get("props", {})), source_id))
            self.db.execute("""INSERT INTO twin_sources
                (tenant_id,source_id,source_kind,status,last_success_at,last_error,
                 last_batch_id,object_count,edge_count)
                VALUES (?,?,?,'healthy',?,NULL,?,?,?)
                ON CONFLICT(tenant_id,source_id) DO UPDATE SET
                source_kind=excluded.source_kind,status='healthy',
                last_success_at=excluded.last_success_at,last_error=NULL,
                last_batch_id=excluded.last_batch_id,
                object_count=excluded.object_count,edge_count=excluded.edge_count""",
                (tenant, source_id, source_kind, now, batch_id,
                 summary["objects"], summary["relationships"]))
            head = self._append_audit(tenant, actor.get("id", "unknown"),
                                      "graph.upsert", source_id,
                                      {"batch_id": batch_id, "objects": summary["objects"],
                                       "relationships": summary["relationships"],
                                       "source_kind": source_kind})
        return {"batch_id": batch_id, "audit_hash": head, **summary}

    def seed_places(self, tenant: str, sites: list[dict]) -> int:
        """Idempotently seed configured tenant places as low-confidence evidence."""
        existing = self.db.execute(
            "SELECT 1 FROM twin_sources WHERE tenant_id=? AND source_id='tenant-config'",
            (tenant,)).fetchone()
        if existing or not sites:
            return 0
        now = datetime.now(timezone.utc).isoformat()
        objects = []
        for site in sites:
            props = {"name": site["name"], "facility_kind": "other"}
            if site.get("lat") is not None and site.get("lon") is not None:
                props.update(lat=site["lat"], lon=site["lon"])
            objects.append({"id": "city." + site["id"], "type": "Facility",
                            "state": "operational", "props": props,
                            "provenance": {"source_ref": "tenant-config://sites/" + site["id"],
                                "observed_at": now,
                                "valid_time": {"from": now, "to": None},
                                "confidence": 0.3, "verification": "unverified"}})
        result = self.put_graph(tenant, {"id": "system-seed", "role": "rendszergazda"},
                                "tenant-config", "tenant_config",
                                {"objects": objects, "relationships": []})
        return result["objects"]

    def ingest_geojson(self, tenant: str, actor: dict, source_id: str,
                       collection: dict, observed_at: str | None = None) -> dict:
        """Adapt Point GeoJSON to CIVITAS place types; unknown fields are dropped."""
        if not isinstance(collection, dict) or collection.get("type") != "FeatureCollection" \
                or not isinstance(collection.get("features"), list) or len(collection["features"]) > 5000:
            raise Rejected("expected a bounded GeoJSON FeatureCollection")
        observed_at = observed_at or datetime.now(timezone.utc).isoformat()
        objects = []
        allowed_types = {"Facility", "Warehouse", "IndustrialPark", "Sensor"}
        for index, feature in enumerate(collection["features"]):
            if not isinstance(feature, dict) or feature.get("type") != "Feature":
                raise Rejected("invalid GeoJSON feature")
            geometry = feature.get("geometry") or {}
            if not isinstance(geometry, dict) or geometry.get("type") != "Point" \
                    or not isinstance(geometry.get("coordinates"), list) \
                    or len(geometry["coordinates"]) < 2:
                raise Rejected("GIS adapter currently requires Point geometry")
            lon, lat = geometry["coordinates"][:2]
            props_in = feature.get("properties") or {}
            if not isinstance(props_in, dict):
                raise Rejected("GeoJSON properties must be an object")
            type_name = props_in.get("civitas_type", "Facility")
            if not isinstance(type_name, str) or type_name not in allowed_types:
                raise Rejected("GIS type is not an allowed place type")
            ext_id = str(feature.get("id", index))[:100]
            object_id = "gis." + hashlib.sha256((source_id + ":" + ext_id).encode()).hexdigest()[:32]
            props = {"name": str(props_in.get("name") or props_in.get("label") or ext_id)[:200],
                     "lat": lat, "lon": lon}
            type_props = self.spec["types"][type_name]["properties"]
            for key in type_props:
                if key not in {"lat", "lon", "name"} and key in props_in:
                    props[key] = props_in[key]
            if type_name == "Facility" and "facility_kind" not in props:
                props["facility_kind"] = "other"
            if type_name == "IndustrialPark":
                props.setdefault("zone_code", "GIS-import")
            if type_name == "Warehouse":
                props.setdefault("capacity_m2", 0)
                props.setdefault("temperature_controlled", False)
            if type_name == "Sensor":
                props.setdefault("sensor_kind", "unspecified")
                props.setdefault("sampling_seconds", 0)
            objects.append({"id": object_id, "type": type_name, "props": props,
                "provenance": {"source_ref": f"gis://{source_id}/{ext_id}",
                    "observed_at": observed_at,
                    "valid_time": {"from": observed_at, "to": None},
                    "confidence": 0.8, "verification": "unverified"}})
        return self.put_graph(tenant, actor, source_id, "gis",
                              {"objects": objects, "relationships": []})

    def ingest_observations(self, tenant: str, actor: dict, source_id: str,
                            observations: list[dict]) -> dict:
        """Adapt sensor readings into immutable evidence objects linked to assets."""
        if not isinstance(observations, list) or not observations or len(observations) > 10000:
            raise Rejected("observations must be a non-empty bounded list")
        objects, edges = [], []
        known = {row[0] for row in self.db.execute(
            "SELECT id FROM twin_objects WHERE tenant_id=?", (tenant,))}
        for row in observations:
            if not isinstance(row, dict):
                raise Rejected("observation must be an object")
            target = row.get("target_id")
            if not isinstance(target, str) or target not in known:
                raise Rejected("unknown sensor target")
            observed = row.get("observed_at")
            if not isinstance(observed, str):
                raise Rejected("observed_at required")
            try:
                parsed = datetime.fromisoformat(observed.replace("Z", "+00:00"))
                if parsed.tzinfo is None:
                    raise ValueError
            except ValueError as error:
                raise Rejected("observation time must include a timezone") from error
            raw_id = str(row.get("id") or digest(row)[:24])
            obs_id = "iot." + hashlib.sha256((source_id + ":" + raw_id).encode()).hexdigest()[:32]
            metric = str(row.get("metric") or "")[:80]
            unit = str(row.get("unit") or "")[:24]
            objects.append({"id": obs_id, "type": "Observation",
                "props": {"name": f"{metric} · {observed}", "metric": metric,
                          "value": row.get("value"), "unit": unit,
                          "quality": row.get("quality", "valid")},
                "provenance": {"source_ref": f"iot://{source_id}/{raw_id}",
                    "observed_at": observed,
                    "valid_time": {"from": row.get("valid_from", observed),
                                   "to": row.get("valid_to")},
                    "confidence": row.get("confidence", 1.0),
                    "verification": row.get("verification", "observed")}})
            edges.append({"source": obs_id, "type": "observes", "target": target})
        return self.put_graph(tenant, actor, source_id, "iot",
                              {"objects": objects, "relationships": edges})

    def graph(self, tenant: str, actor: dict, purpose: str = "uzemeltetes") -> dict:
        total = self.db.execute("SELECT COUNT(*) FROM twin_objects WHERE tenant_id=?",
                                (tenant,)).fetchone()[0]
        rows = self.db.execute("SELECT * FROM twin_objects WHERE tenant_id=? ORDER BY id LIMIT 5000",
                               (tenant,)).fetchall()
        all_objects = []
        for row in rows:
            type_def = self.spec["types"][row["type"]]
            all_objects.append({"id": row["id"], "type": row["type"], "label_hu": type_def["label_hu"],
                "domain": type_def["domain"], "state": row["state"],
                "props": json.loads(row["props"]), "provenance": json.loads(row["provenance"]),
                "classification": row["classification"], "source_id": row["source_id"],
                "updated_at": row["updated_at"]})
        result = filter_records([{"id": obj["id"], "marking": obj["classification"]}
                                 for obj in all_objects], actor.get("role", ""), purpose)
        allowed_ids = {item["id"] for item in result["records"]}
        visible = []
        for obj in all_objects:
            if obj["id"] not in allowed_ids:
                continue
            if actor.get("role") not in _SENSITIVE_ROLES:
                sensitive = {key for key, rule in self._properties_for(obj["type"]).items()
                             if rule.get("sensitive")}
                for key in sensitive:
                    obj["props"].pop(key, None)
            visible.append(obj)
        edge_total = self.db.execute("SELECT COUNT(*) FROM twin_edges WHERE tenant_id=?",
                                     (tenant,)).fetchone()[0]
        edge_rows = self.db.execute("SELECT * FROM twin_edges WHERE tenant_id=? "
                                    "ORDER BY source,rel,target LIMIT 12000",
                                    (tenant,)).fetchall()
        edges = [{"source": row["source"], "type": row["rel"], "target": row["target"],
                  "props": json.loads(row["props"])} for row in edge_rows
                 if row["source"] in allowed_ids and row["target"] in allowed_ids]
        audit = self.audit_status(tenant)
        return {"tenant_id": tenant, "objects": visible, "relationships": edges,
                "withheld_objects": result["withheld"],
                "truncated": total > len(rows) or edge_total > len(edge_rows),
                "audit": audit}

    def operations_summary(self, tenant: str, actor: dict) -> dict:
        """A compact, tenant-scoped control-room view built from the typed graph."""
        graph = self.graph(tenant, actor, "uzemeltetes")
        now = datetime.now(timezone.utc)
        since = now.timestamp() - 30 * 86400
        types, domains = {}, {}
        work_orders, incidents, degraded = [], [], []
        synthetic = 0
        for obj in graph["objects"]:
            types[obj["type"]] = types.get(obj["type"], 0) + 1
            domains[obj["domain"]] = domains.get(obj["domain"], 0) + 1
            provenance = obj["provenance"]
            if (provenance.get("verification") == "assumption" or
                    str(provenance.get("source_ref", "")).startswith("demo://")):
                synthetic += 1
            if obj["type"] == "WorkOrder" and obj.get("state") in {
                    "open", "assigned", "in_progress", "blocked"}:
                work_orders.append({"id": obj["id"], "name": obj["props"].get("name", obj["id"]),
                    "state": obj["state"], "priority": obj["props"].get("priority", 0),
                    "source_ref": provenance.get("source_ref")})
            if obj["type"] == "Facility" and obj.get("state") in {"degraded", "closed"}:
                degraded.append({"id": obj["id"], "name": obj["props"].get("name", obj["id"]),
                                 "state": obj["state"], "source_ref": provenance.get("source_ref")})
            if obj["type"] in {"Event", "WorkOrder"} and obj["props"].get("severity") in {"high", "critical"}:
                occurred = obj["props"].get("occurred_at") or provenance.get("valid_time", {}).get("from")
                try:
                    parsed = datetime.fromisoformat(str(occurred).replace("Z", "+00:00"))
                    if parsed.tzinfo is not None and parsed.timestamp() >= since:
                        incidents.append({"id": obj["id"], "name": obj["props"].get("name", obj["id"]),
                            "severity": obj["props"].get("severity"), "occurred_at": occurred,
                            "source_ref": provenance.get("source_ref")})
                except (TypeError, ValueError, OverflowError):
                    continue
        sources = [dict(row) for row in self.db.execute(
            "SELECT source_id,source_kind,status,last_success_at,object_count,edge_count "
            "FROM twin_sources WHERE tenant_id=? ORDER BY source_id", (tenant,))]
        return {"tenant_id": tenant, "object_count": len(graph["objects"]),
            "relationship_count": len(graph["relationships"]), "type_counts": types,
            "domain_counts": domains, "open_work_orders": sorted(work_orders,
                key=lambda item: (-item["priority"], item["id"])),
            "recent_high_severity_events": sorted(incidents,
                key=lambda item: item["occurred_at"], reverse=True),
            "degraded_facilities": degraded, "synthetic_object_count": synthetic,
            "sources": sources, "audit": graph["audit"]}

    def _properties_for(self, type_name):
        properties, current = {}, type_name
        while current:
            definition = self.spec["types"][current]
            properties.update(definition["properties"])
            current = definition.get("extends")
        return properties

    def sources(self, tenant: str, actor: dict) -> list[dict]:
        if actor.get("role") not in _WRITE_ROLES | {"karbantarto", "szolgaltato"}:
            raise Rejected("source inventory permission required")
        return [dict(row) for row in self.db.execute(
            "SELECT source_id,source_kind,status,last_success_at,last_error,last_batch_id,object_count,edge_count "
            "FROM twin_sources WHERE tenant_id=? ORDER BY source_id", (tenant,))]

    def geojson(self, tenant: str, actor: dict) -> dict:
        graph = self.graph(tenant, actor)
        features = []
        for obj in graph["objects"]:
            props = obj["props"]
            if props.get("lat") is None or props.get("lon") is None:
                continue
            features.append({"type": "Feature", "geometry": {"type": "Point",
                "coordinates": [props["lon"], props["lat"]]},
                "properties": {"id": obj["id"], "name": props.get("name", obj["id"]),
                    "type": obj["type"], "state": obj.get("state") or "unknown",
                    "source_id": obj["source_id"],
                    "verification": obj["provenance"]["verification"],
                    "confidence": obj["provenance"]["confidence"]}})
        return {"type": "FeatureCollection", "features": features,
                "withheld_objects": graph["withheld_objects"]}

    def consume_connector_nonce(self, tenant: str, source_id: str, nonce: str,
                                timestamp: str, body: bytes) -> None:
        """Reject duplicate signed webhook deliveries within their freshness window."""
        if not isinstance(nonce, str) or not re.fullmatch(r"[A-Za-z0-9_-]{16,128}", nonce):
            raise Rejected("connector nonce required")
        self._valid_source(source_id)
        try:
            expires = int(timestamp) + 300
        except (TypeError, ValueError) as error:
            raise Rejected("invalid connector timestamp") from error
        with self._lock, self.db:
            self.db.execute("DELETE FROM twin_connector_nonces WHERE expires_at<?",
                            (int(time.time()),))
            try:
                self.db.execute("INSERT INTO twin_connector_nonces VALUES (?,?,?,?)",
                    (tenant, source_id, nonce, expires))
            except sqlite3.IntegrityError as error:
                raise Rejected("replayed connector request") from error

    def audit_status(self, tenant: str) -> dict:
        previous, expected = "0" * 64, 1
        for row in self.db.execute(
                "SELECT * FROM twin_audit WHERE tenant_id=? ORDER BY seq", (tenant,)):
            if row["seq"] != expected or row["prev_hash"] != previous:
                return {"valid": False, "events": expected - 1}
            try:
                event_payload = json.loads(row["payload"])
            except (TypeError, json.JSONDecodeError):
                return {"valid": False, "events": expected - 1}
            if not isinstance(event_payload, dict):
                return {"valid": False, "events": expected - 1}
            if row["action"] == "graph.upsert":
                batch = self.db.execute(
                    "SELECT payload FROM twin_batches WHERE tenant_id=? AND batch_id=?",
                    (tenant, event_payload.get("batch_id"))).fetchone()
                if batch is None:
                    return {"valid": False, "events": expected - 1}
                try:
                    batch_graph = json.loads(batch["payload"])
                    if digest([tenant, row["entity_id"], batch_graph]) != event_payload["batch_id"]:
                        return {"valid": False, "events": expected - 1}
                except (TypeError, ValueError, json.JSONDecodeError):
                    return {"valid": False, "events": expected - 1}
            event = {"tenant_id": tenant, "seq": row["seq"], "actor": row["actor"],
                     "action": row["action"], "entity_id": row["entity_id"],
                     "payload": event_payload, "prev_hash": row["prev_hash"]}
            if row["created_at"] is not None:
                event["created_at"] = row["created_at"]
            if digest(event) != row["hash"]:
                return {"valid": False, "events": expected - 1}
            expected, previous = expected + 1, row["hash"]
        return {"valid": True, "events": expected - 1,
                "head": previous if expected > 1 else None}

    def audit_events(self, tenant: str, actor: dict, limit: int = 100) -> list[dict]:
        if actor.get("role") not in {"polgarmester", "rendszergazda", "ugyvezeto"}:
            raise Rejected("audit permission required")
        if type(limit) is not int or not 1 <= limit <= 1000:
            raise Rejected("invalid audit limit")
        return [{"seq": row["seq"], "actor": row["actor"], "action": row["action"],
                 "entity_id": row["entity_id"], "payload": json.loads(row["payload"]),
                 "created_at": row["created_at"], "hash": row["hash"]}
                for row in self.db.execute(
            "SELECT * FROM twin_audit WHERE tenant_id=? ORDER BY seq DESC LIMIT ?",
            (tenant, limit))]


def verify_connector_signature(secret: str, body: bytes, signature: str,
                                timestamp: str, nonce: str,
                                now: int | None = None) -> bool:
    """Verify HMAC over timestamp, one-time nonce and exact request bytes.

    Deployments must provide a unique 32+ char secret per connector and
    protect it with their secret manager. The nonce is persisted after
    signature validation so the same delivery cannot be replayed.
    """
    if not isinstance(secret, str) or len(secret) < 32 or not isinstance(body, bytes):
        return False
    if not isinstance(nonce, str) or not re.fullmatch(r"[A-Za-z0-9_-]{16,128}", nonce):
        return False
    try:
        signed_at = int(timestamp)
    except (TypeError, ValueError):
        return False
    if abs((int(time.time()) if now is None else now) - signed_at) > 300:
        return False
    material = timestamp.encode("ascii") + b"." + nonce.encode("ascii") + b"." + body
    expected = "sha256=" + hmac.new(secret.encode("utf-8"), material, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature or "")
