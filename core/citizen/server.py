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
from .frontline import Frontline
from .kernel import Kernel, Rejected
from .migrations import migrate
from .store import RecordStore

DB_PATH = os.environ.get("CITIZEN_DB", "citizen.db")
_tenant = load_tenant()
_db = sqlite3.connect(DB_PATH, check_same_thread=False)
_auth = AuthStore(_db, set(_tenant["roles"]))
_records = RecordStore(_db)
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

PAGE = """<!doctype html>
<html lang="hu"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Citizen</title>
<style>
body{font-family:system-ui,sans-serif;margin:0;background:#0f1420;color:#e8ecf4}
main{max-width:760px;margin:0 auto;padding:20px}
#log{white-space:pre-wrap;background:#171e2e;border-radius:14px;padding:16px;min-height:300px}
row{display:flex;gap:8px;margin-top:12px}
input{flex:1;padding:14px;border-radius:12px;border:1px solid #334;background:#171e2e;color:#fff;font-size:16px}
button{padding:14px 18px;border-radius:12px;border:0;background:#2f6fed;color:#fff;font-size:16px}
.small{color:#9fb0c9;font-size:14px}
</style></head><body><main>
<h1>Citizen</h1>
<p class="small">Szuverén operatív döntési kernel – demó. Kérdezz magyarul.</p>
<div id="log">Példa: „A fürdő kivételével novemberben ne az őrzést, hanem az energiát vizsgáld!”</div>
<row><input id="q" placeholder="Írd ide a kérdésed…"><button onclick="send()">Küldés</button></row>
<script>
async function send(){
  const q=document.getElementById('q').value;
  const log=document.getElementById('log');
  log.textContent='Dolgozom…';
  const r=await fetch('/api/ask',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({sentence:q})});
  const d=await r.json();
  log.textContent=d.report_hu||d.question_hu||JSON.stringify(d,null,2);
}
</script></main></body></html>"""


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
        if self.path == "/health":
            self._json(200, {"status": "ok", "service": "citizen-core"})
            return
        if self.path in ("/api/frontline/brief", "/api/map"):
            try:
                self._actor()
            except AuthError as error:
                self._json(401, {"status": "auth_error", "question_hu": str(error)})
                return
            if self.path == "/api/frontline/brief":
                from datetime import date
                self._json(200, {"brief_hu": _frontline.morning_brief(
                    date.today().isoformat())})
            else:
                features = []
                for site in _tenant.get("sites", []):
                    if site.get("lat") is not None and site.get("lon") is not None:
                        features.append({
                            "type": "Feature",
                            "geometry": {"type": "Point",
                                         "coordinates": [site["lon"], site["lat"]]},
                            "properties": {"id": site["id"], "name": site["name"]}})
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
                result = import_xlsx(name, data) if name.lower().endswith(".xlsx") \
                    else import_csv(name, data)
                stored = _records.save_import(result.records)
                self._json(200, {"stored": stored,
                                 "quarantine_hu": result.issue_list_hu,
                                 "dropped_pii_columns": result.dropped_pii_columns})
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
