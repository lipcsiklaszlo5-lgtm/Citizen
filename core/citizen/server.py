"""Minimal local server: chat UI + map placeholder + /api/ask.

Standard library only. Run: python3 -m citizen.server
Then open http://127.0.0.1:8765
"""
from __future__ import annotations

import base64
import json
import logging
import os
import secrets
from pathlib import Path
import sqlite3
from urllib.parse import parse_qs, urlsplit
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .app import EXAMPLES, ask, load_tenant
from .auth import AuthError, AuthStore
from .data_engineer import import_csv, import_xlsx
from .document_import import (document_records, document_summary_hu,
                              extract_docx_text)
from .pdf_import import extract_pdf_text
from .data_quality import quality_report, quality_summary_hu
from .frontline import Frontline
from .kernel import Kernel, Rejected
from .migrations import migrate
from .approvals import ApprovalError, ApprovalStore
from .dashboard import dashboard_payload
from .site_state import site_states
from .store import RecordStore
from .twin import TwinStore, verify_connector_signature
from .demo_data import demo_month, seed_demo_city
from .orchestrator import GoalAccessError, GoalError, build_citizen_core, interpret_goal_hu

def _default_db_path() -> str:
    """Absolute database path, independent of the start directory.

    A relative path meant starting the server from another folder
    silently created an empty database and imports seemed to vanish.
    Existing databases next to the code are adopted once.
    """
    target = Path.home() / ".local" / "share" / "citizen" / "citizen.db"
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        candidates = [Path.cwd() / "citizen.db",
                      Path(__file__).resolve().parent.parent / "citizen.db",
                      Path.cwd() / "core" / "citizen.db"]
        existing = [c for c in candidates if c.exists()]
        if existing:
            import shutil
            shutil.copy2(max(existing, key=lambda c: c.stat().st_size),
                         target)
    return str(target)


DB_PATH = os.environ.get("CITIZEN_DB") or _default_db_path()
_tenant = load_tenant()
_db = sqlite3.connect(DB_PATH, check_same_thread=False)
_auth = AuthStore(_db, set(_tenant["roles"]))
_records = RecordStore(_db)
_approvals = ApprovalStore(_db)
_model = json.loads((EXAMPLES / "model_nyirbator.json").read_text(encoding="utf-8"))
_kernel = Kernel(_model, DB_PATH)
_frontline = Frontline(_kernel, _tenant["name"])
migrate(_db)
_twin_spec = json.loads((EXAMPLES / "civitas_ontology.json").read_text(encoding="utf-8"))
_twin_db = (_db if DB_PATH == ":memory:" else
            sqlite3.connect(DB_PATH, check_same_thread=False, timeout=10))
_twin = TwinStore(_twin_db, _twin_spec)
_twin.seed_places(_tenant["tenant_id"], _tenant.get("sites", []))
_DEMO_ENABLED = os.environ.get("CITIZEN_DEMO_DATA", "1").strip().lower() not in {"0", "false", "no"}
_demo_status = (seed_demo_city(_twin, _tenant["tenant_id"]) if _DEMO_ENABLED else
                {"enabled": False, "synthetic": False, "tenant_id": _tenant["tenant_id"]})
_goal_db = (_db if DB_PATH == ":memory:" else
            sqlite3.connect(DB_PATH, check_same_thread=False, timeout=10))
_goal_runtime = build_citizen_core(_goal_db, _twin)
logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s %(levelname)s %(message)s')
_log = logging.getLogger('citizen')
_admin_user = os.environ.get("CITIZEN_ADMIN_USER")
_admin_password = os.environ.get("CITIZEN_ADMIN_PASSWORD")
if bool(_admin_user) != bool(_admin_password):
    raise RuntimeError("CITIZEN_ADMIN_USER és CITIZEN_ADMIN_PASSWORD együtt állítandó be.")
if _admin_user and _admin_password:
    try:
        _auth.create_user(_admin_user, _tenant["roles"][0], _admin_password)
    except AuthError as error:
        if "már létezik" not in str(error):
            raise
elif _db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
    _admin_user = "polgarmester"
    _admin_password = secrets.token_urlsafe(18)
    _auth.create_user(_admin_user, _tenant["roles"][0], _admin_password)
    if DB_PATH != ":memory:":
        credential_path = Path(os.environ.get(
            "CITIZEN_PILOT_CREDENTIALS", DB_PATH + ".pilot-credentials.txt"))
        credential_path.parent.mkdir(parents=True, exist_ok=True)
        credential_path.write_text(
            f"Citizen local pilot login\nUser: {_admin_user}\nPassword: {_admin_password}\n"
            "Change by replacing this local pilot database/user before production.\n",
            encoding="utf-8")
        try:
            os.chmod(credential_path, 0o600)
        except OSError:
            pass
        print(f"Pilot belépési adatok: {credential_path}")
    print(f"Pilot belépés — felhasználó: {_admin_user} · jelszó: {_admin_password}")
if _DEMO_ENABLED:
    _log.warning("SYNTHETIC PILOT DATA enabled: %s objects, %s relationships; not real city data.",
                 _demo_status["object_count"], _demo_status["relationship_count"])

PAGE = (Path(__file__).with_name("work_ui.html")
        .read_text(encoding="utf-8"))


class Handler(BaseHTTPRequestHandler):
    def _send(self, status: int, body: bytes, content_type: str):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; "
                         "style-src 'self' 'unsafe-inline'; "
                         "script-src 'self' 'unsafe-inline'; "
                         "img-src 'self' data: https://*.basemaps.cartocdn.com")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8")

    def _actor(self):
        header = self.headers.get("Authorization", "")
        token = header[7:] if header.startswith("Bearer ") else None
        return _auth.authenticate(token)

    def _read_json(self, limit=2_000_000):
        length = int(self.headers.get("Content-Length", 0))
        if length < 0 or length > limit:
            raise ValueError("request too large")
        self._raw_body = self.rfile.read(length) or b"{}"
        return json.loads(self._raw_body)

    def _ingest_twin(self, source_id, actor, payload):
        if not isinstance(payload, dict):
            raise ValueError("request body must be an object")
        kind = payload.get("source_kind")
        if not isinstance(kind, str):
            raise Rejected("source kind is required")
        if kind == "gis":
            return _twin.ingest_geojson(_tenant["tenant_id"], actor, source_id,
                                        payload.get("collection"), payload.get("observed_at"))
        if kind == "iot":
            return _twin.ingest_observations(_tenant["tenant_id"], actor, source_id,
                                              payload.get("observations"))
        if kind in {"manual", "tms", "mes"}:
            return _twin.put_graph(_tenant["tenant_id"], actor, source_id, kind,
                                   payload.get("graph"))
        raise Rejected("unsupported source kind")

    def do_GET(self):
        route = urlsplit(self.path).path
        goal_parts = route.strip("/").split("/")
        goal_detail = len(goal_parts) == 3 and goal_parts[:2] == ["api", "goals"]
        static_assets = {
            "/leaflet/leaflet.js": ("leaflet/leaflet.js", "text/javascript; charset=utf-8"),
            "/leaflet/leaflet.css": ("leaflet/leaflet.css", "text/css; charset=utf-8"),
            "/leaflet/images/layers.png": ("leaflet/images/layers.png", "image/png"),
            "/leaflet/images/layers-2x.png": ("leaflet/images/layers-2x.png", "image/png"),
            "/leaflet/images/marker-icon.png": ("leaflet/images/marker-icon.png", "image/png"),
            "/leaflet/images/marker-icon-2x.png": ("leaflet/images/marker-icon-2x.png", "image/png"),
            "/leaflet/images/marker-shadow.png": ("leaflet/images/marker-shadow.png", "image/png"),
        }
        if route in static_assets:
            relative, content_type = static_assets[route]
            body = (Path(__file__).with_name("static") / relative).read_bytes()
            self._send(200, body, content_type)
            return
        if route == "/logo.png":
            body = (Path(__file__).with_name("logo.png")).read_bytes()
            self._send(200, body, "image/png")
            return
        if route == "/health":
            self._json(200, {"status": "ok", "service": "citizen-core"})
            return
        if route in ("/api/frontline/brief", "/api/map",
                         "/api/dashboard", "/api/objects", "/api/imports",
                         "/api/twin/graph", "/api/twin/sources", "/api/twin/audit",
                         "/api/goals", "/api/pilot/status", "/api/operations/summary") or goal_detail:
            try:
                actor = self._actor()
            except AuthError as error:
                self._json(401, {"status": "auth_error", "question_hu": str(error)})
                return
            if route == "/api/goals":
                self._json(200, {"runs": _goal_runtime.list_runs(_tenant["tenant_id"], actor)})
            elif route == "/api/pilot/status":
                self._json(200, {"pilot": _demo_status})
            elif route == "/api/operations/summary":
                self._json(200, _twin.operations_summary(_tenant["tenant_id"], actor))
            elif goal_detail:
                run_id = goal_parts[2]
                try:
                    self._json(200, _goal_runtime.get_run(_tenant["tenant_id"], run_id, actor))
                except GoalAccessError as error:
                    self._json(403, {"status": "forbidden", "question_hu": str(error)})
                except GoalError as error:
                    self._json(404, {"status": "not_found", "question_hu": str(error)})
            elif route == "/api/twin/graph":
                purpose = parse_qs(urlsplit(self.path).query).get("purpose", ["uzemeltetes"])[0]
                if purpose not in {"uzemeltetes", "elemzes", "jelentes", "audit"}:
                    self._json(400, {"status": "invalid_purpose"})
                else:
                    self._json(200, _twin.graph(_tenant["tenant_id"], actor, purpose))
            elif route == "/api/twin/sources":
                try:
                    self._json(200, {"sources": _twin.sources(_tenant["tenant_id"], actor)})
                except Rejected as error:
                    self._json(403, {"status": "forbidden", "question_hu": str(error)})
            elif route == "/api/twin/audit":
                try:
                    status = _twin.audit_status(_tenant["tenant_id"])
                    self._json(200, {"integrity": status,
                                     "events": _twin.audit_events(_tenant["tenant_id"], actor)})
                except Rejected as error:
                    self._json(403, {"status": "forbidden", "question_hu": str(error)})
            elif route == "/api/imports":
                self._json(200, {"batches": _records.import_batches(),
                                 "audit": _records.audit_events()})
            elif route == "/api/objects":
                records = _records.all_records()
                self._json(200, {
                    "tenant": _tenant["name"],
                    "sites": _tenant.get("sites", []),
                    "record_count": len(records),
                    "metrics": sorted({r["metric"] for r in records})})
            elif route == "/api/dashboard":
                records = _records.all_records()
                if not records:
                    from .app import DEMO_CSV
                    from .data_engineer import import_csv as _ic
                    records = _ic("demo-energia.csv", DEMO_CSV).records
                    # demo site spellings -> tenant ids
                    from .app import _site_resolver, _fold
                    by_spelling, _ = _site_resolver(_tenant)
                    records = [r | {"site": by_spelling.get(
                        _fold(r["site"]), r["site"])} for r in records]
                payload = dashboard_payload(_tenant, records)
                payload["record_count"] = len(records)
                payload["data_source"] = (
                    "importált adat" if _records.all_records()
                    else "bemutató adat")
                self._json(200, payload)
            elif route == "/api/frontline/brief":
                from datetime import date
                self._json(200, {"brief_hu": _frontline.morning_brief(
                    date.today().isoformat())})
            else:
                states = site_states(_tenant, _records.all_records())
                geo = _twin.geojson(_tenant["tenant_id"], actor)
                for feature in geo["features"]:
                    object_id = feature["properties"]["id"]
                    site_id = object_id.removeprefix("city.")
                    state = states.get(site_id, {})
                    feature["properties"]["state"] = state.get("state", "green")
                    feature["properties"]["reason_hu"] = state.get("reason_hu", "Állapot rendben")
                represented = {f["properties"]["id"].removeprefix("city.")
                               for f in geo["features"]}
                geo["sites_without_coordinates"] = [
                    site["id"] for site in _tenant.get("sites", [])
                    if "city." + site["id"] not in represented]
                self._json(200, geo)
            return
        if route not in ("/", "/index.html"):
            self._send(404, b'{"error": "not found"}', "application/json")
            return
        self._send(200, PAGE.encode("utf-8"), "text/html; charset=utf-8")

    def do_POST(self):
        request_path = urlsplit(self.path).path
        goal_parts = request_path.strip("/").split("/")
        try:
            payload = self._read_json()
        except (ValueError, TypeError):
            self._json(400, {"status": "clarification",
                             "question_hu": "Nem értettem a kérést."})
            return
        try:
            if self.path == "/api/login":
                token = _auth.login(str(payload.get("user", "")),
                                    str(payload.get("password", "")))
                self._json(200, {"token": token})
                return
            if self.path == "/api/twin/connectors/ingest":
                source_id = self.headers.get("X-Citizen-Connector", "")
                timestamp = self.headers.get("X-Citizen-Timestamp", "")
                nonce = self.headers.get("X-Citizen-Nonce", "")
                signature = self.headers.get("X-Citizen-Signature", "")
                try:
                    connector_secrets = json.loads(os.environ.get(
                        "CITIZEN_CONNECTOR_SECRETS", "{}"))
                except json.JSONDecodeError:
                    connector_secrets = {}
                secret = connector_secrets.get(source_id) if isinstance(connector_secrets, dict) else None
                if not verify_connector_signature(secret, self._raw_body, signature, timestamp, nonce):
                    self._json(401, {"status": "connector_auth_error"})
                    return
                _twin.consume_connector_nonce(_tenant["tenant_id"], source_id, nonce,
                                              timestamp, self._raw_body)
                actor = {"id": "connector:" + source_id, "role": "rendszergazda"}
                payload["source_id"] = source_id
                result = self._ingest_twin(source_id, actor, payload)
                self._json(200, result)
                return
            actor = self._actor()
            if request_path == "/api/goals/interpret":
                self._json(200, interpret_goal_hu(payload.get("sentence", "")))
                return
            if request_path == "/api/goals":
                goal_type = payload.get("goal_type")
                request_data = {"period_from": payload.get("period_from"),
                                "period_to": payload.get("period_to"),
                                "facility_ids": payload.get("facility_ids", [])}
                self._json(200, _goal_runtime.create_goal(_tenant["tenant_id"],
                    goal_type, request_data, actor))
                return
            if len(goal_parts) == 4 and goal_parts[:2] == ["api", "goals"] \
                    and goal_parts[3] == "resume":
                self._json(200, _goal_runtime.resume(_tenant["tenant_id"], goal_parts[2], actor))
                return
            if len(goal_parts) == 4 and goal_parts[:2] == ["api", "goals"] \
                    and goal_parts[3] == "approve":
                self._json(200, _goal_runtime.decide_approval(_tenant["tenant_id"],
                    goal_parts[2], payload.get("approval_id"), payload.get("approve"), actor))
                return
            if self.path == "/api/twin/ingest":
                if actor.get("role") not in {"polgarmester", "rendszergazda", "ugyvezeto",
                                               "intezmenyvezeto"}:
                    raise AuthError("Ehhez ontológiaíró jogosultság kell.")
                source_id = str(payload.get("source_id", ""))
                self._json(200, self._ingest_twin(source_id, actor, payload))
                return
            if self.path == "/api/ask":
                sentence = payload.get("sentence", "")
                if not isinstance(sentence, str) or len(sentence) > 4000:
                    raise ValueError("sentence")
                self._json(200, ask(sentence, _tenant, _records.all_records()))
                return
            if self.path == "/api/import":
                if actor["role"] not in ("polgarmester", "intezmenyvezeto",
                                         "rendszergazda", "ugyvezeto",
                                         "telephelyvezeto"):
                    raise AuthError("Ehhez a művelethez vezetői jogosultság kell.")
                name = str(payload.get("file_name", "import.csv"))
                data = base64.b64decode(payload.get("content_base64", ""))
                lowered = name.lower()
                if lowered.endswith((".pdf", ".docx")):
                    extracted = extract_pdf_text(data) \
                        if lowered.endswith(".pdf") \
                        else extract_docx_text(data)
                    summary = document_summary_hu(name, extracted)
                    doc_records = document_records(name, extracted)
                    batch = _records.save_import_batch(doc_records, name, actor["id"])
                    stored_doc = batch["stored"]
                    summary["records_extracted"] = len(doc_records)
                    self._json(200, {"stored": stored_doc, "batch_id": batch["batch_id"],
                                     "document": summary,
                                     "quarantine_hu":
                                         [summary["issue_hu"]]
                                         if summary["issue_hu"] else [],
                                     "dropped_pii_columns": []})
                    return
                result = import_xlsx(name, data) if lowered.endswith(".xlsx") \
                    else import_csv(name, data)
                batch = _records.save_import_batch(result.records, name, actor["id"])
                stored = batch["stored"]
                quality = quality_report(result.records)
                self._json(200, {"stored": stored, "batch_id": batch["batch_id"],
                                 "quarantine_hu": result.issue_list_hu[:50],
                                 "quarantine_count": len(result.quarantine),
                                 "quality_hu": quality_summary_hu(quality),
                                 "quality_clean": quality["clean"],
                                 "dropped_pii_columns": result.dropped_pii_columns})
                return
            if self.path == "/api/imports/mark-erroneous":
                if actor["role"] not in ("polgarmester", "intezmenyvezeto",
                                         "rendszergazda", "ugyvezeto"):
                    raise AuthError("Ehhez vezetői jogosultság kell.")
                try:
                    result = _records.mark_batch_erroneous(
                        str(payload.get("batch_id", "")), actor["id"],
                        str(payload.get("reason", "téves export")))
                except ValueError as error:
                    self._json(400, {"status": "error",
                                     "question_hu": str(error)})
                    return
                self._json(200, result)
                return
            if self.path.startswith("/api/god/"):
                if actor["role"] not in ("polgarmester", "rendszergazda"):
                    raise AuthError(
                        "God mode csak polgármesternek és rendszergazdának.")
                try:
                    if self.path == "/api/god/update-record":
                        result = _records.god_update_record(
                            str(payload.get("site", "")),
                            str(payload.get("period", "")),
                            str(payload.get("metric", "")),
                            float(payload.get("value")), actor["id"])
                    elif self.path == "/api/god/delete-record":
                        result = _records.god_delete_record(
                            str(payload.get("site", "")),
                            str(payload.get("period", "")),
                            str(payload.get("metric", "")), actor["id"])
                    elif self.path == "/api/god/delete-batch":
                        result = _records.god_delete_batch(
                            str(payload.get("batch_id", "")), actor["id"])
                    else:
                        self._json(404, {"error": "not found"})
                        return
                except (ValueError, TypeError) as error:
                    self._json(400, {"status": "error",
                                     "question_hu": str(error)})
                    return
                self._json(200, result)
                return
            if self.path == "/api/approvals":
                self._json(200, {"pending": _approvals.pending()})
                return
            if self.path == "/api/approvals/decide":
                try:
                    result = _approvals.decide(
                        str(payload.get("id", "")),
                        bool(payload.get("approve")), actor)
                except ApprovalError as error:
                    self._json(403, {"status": "approval_error",
                                     "question_hu": str(error)})
                    return
                self._json(200, result)
                return
            if self.path == "/api/frontline/event":
                site = str(payload.get("site", ""))
                summary = str(payload.get("summary", ""))[:500]
                if not site or not summary:
                    raise ValueError("site and summary required")
                self._json(200, _frontline.record_event(actor, site, summary))
                return
            self._json(404, {"error": "not found"})
        except AuthError as error:
            self._json(401, {"status": "auth_error", "question_hu": str(error)})
        except GoalAccessError as error:
            self._json(403, {"status": "forbidden", "question_hu": str(error)})
        except GoalError as error:
            self._json(400, {"status": "goal_error", "question_hu": str(error)})
        except (ValueError, TypeError, KeyError, Rejected):
            self._json(400, {"status": "clarification",
                             "question_hu": "Nem értettem a kérést. Írd le magyarul, egy mondatban, mit vizsgáljak!"})

    def log_message(self, format, *args):
        _log.info('%s %s', self.command, self.path)


def main():
    port = int(os.environ.get("CITIZEN_PORT", "8765"))
    host = os.environ.get("CITIZEN_HOST", "127.0.0.1")
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"Citizen fut: http://{host}:{port} (Ctrl+C leállítja)")
    server.serve_forever()


if __name__ == "__main__":
    main()
