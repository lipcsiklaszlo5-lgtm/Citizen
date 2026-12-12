"""Minimal local server: chat UI + map placeholder + /api/ask.

Standard library only. Run: python3 -m citizen.server
Then open http://127.0.0.1:8765
"""
from __future__ import annotations

import base64
import json
import logging
import os
from pathlib import Path
import sqlite3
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
logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s %(levelname)s %(message)s')
_log = logging.getLogger('citizen')
_admin_user = os.environ.get("CITIZEN_ADMIN_USER")
_admin_password = os.environ.get("CITIZEN_ADMIN_PASSWORD")
if _admin_user and _admin_password:
    try:
        _auth.create_user(_admin_user, _tenant["roles"][0], _admin_password)
    except AuthError:
        pass

PAGE = (Path(__file__).with_name("work_ui.html")
        .read_text(encoding="utf-8"))


class Handler(BaseHTTPRequestHandler):
    def _send(self, status: int, body: bytes, content_type: str):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; "
                         "style-src 'unsafe-inline'; script-src 'unsafe-inline'")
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
        return json.loads(self.rfile.read(length) or b"{}")

    def do_GET(self):
        if self.path == "/logo.png":
            body = (Path(__file__).with_name("logo.png")).read_bytes()
            self._send(200, body, "image/png")
            return
        if self.path == "/health":
            self._json(200, {"status": "ok", "service": "citizen-core"})
            return
        if self.path in ("/api/frontline/brief", "/api/map",
                         "/api/dashboard", "/api/objects", "/api/imports"):
            try:
                self._actor()
            except AuthError as error:
                self._json(401, {"status": "auth_error", "question_hu": str(error)})
                return
            if self.path == "/api/imports":
                self._json(200, {"batches": _records.import_batches(),
                                 "audit": _records.audit_events()})
            elif self.path == "/api/objects":
                records = _records.all_records()
                self._json(200, {
                    "tenant": _tenant["name"],
                    "sites": _tenant.get("sites", []),
                    "record_count": len(records),
                    "metrics": sorted({r["metric"] for r in records})})
            elif self.path == "/api/dashboard":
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
            elif self.path == "/api/frontline/brief":
                from datetime import date
                self._json(200, {"brief_hu": _frontline.morning_brief(
                    date.today().isoformat())})
            else:
                states = site_states(_tenant, _records.all_records())
                features = []
                for site in _tenant.get("sites", []):
                    if site.get("lat") is not None and site.get("lon") is not None:
                        features.append({
                            "type": "Feature",
                            "geometry": {"type": "Point",
                                         "coordinates": [site["lon"], site["lat"]]},
                            "properties": {"id": site["id"], "name": site["name"],
                                           "state": states.get(site["id"], {}).get("state", "green"),
                                           "reason_hu": states.get(site["id"], {}).get("reason_hu", "")}})
                self._json(200, {"type": "FeatureCollection", "features": features,
                                 "sites_without_coordinates": [
                                     s["id"] for s in _tenant.get("sites", [])
                                     if s.get("lat") is None]})
            return
        if self.path not in ("/", "/index.html"):
            self._send(404, b'{"error": "not found"}', "application/json")
            return
        self._send(200, PAGE.encode("utf-8"), "text/html; charset=utf-8")

    def do_POST(self):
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
            actor = self._actor()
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
        except (ValueError, TypeError, KeyError, Rejected):
            self._json(400, {"status": "clarification",
                             "question_hu": "Nem értettem a kérést. Írd le magyarul, egy mondatban, mit vizsgáljak!"})

    def log_message(self, format, *args):
        _log.info('%s %s', self.command, self.path)


def main():
    port = int(os.environ.get("CITIZEN_PORT", "8765"))
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Citizen fut: http://127.0.0.1:{port} (Ctrl+C leállítja)")
    server.serve_forever()


if __name__ == "__main__":
    main()
