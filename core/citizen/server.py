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
<title>Citizen – Nyírbátor</title>
<style>
body{font-family:system-ui,sans-serif;margin:0;background:#0f1420;color:#e8ecf4}
main{max-width:900px;margin:0 auto;padding:20px}
.card{background:#171e2e;border-radius:14px;padding:16px;margin:14px 0}
#log{white-space:pre-wrap;min-height:180px}
input,select{padding:12px;border-radius:10px;border:1px solid #334;background:#0f1420;color:#fff;font-size:16px;margin:4px 0}
button{padding:12px 16px;border-radius:10px;border:0;background:#2f6fed;color:#fff;font-size:16px;margin:4px 4px 4px 0}
.small{color:#9fb0c9;font-size:14px}
canvas{width:100%;height:320px;background:#101827;border-radius:12px}
.wide{width:calc(100% - 28px)}
</style></head><body><main>
<h1>Citizen</h1>
<p class="small">Szuverén operatív döntési kernel – Nyírbátor demó. A térképi koordináták bemutató értékek.</p>

<div class="card"><h2>Bejelentkezés</h2>
<input id="user" placeholder="Felhasználó" value="polgarmester">
<input id="pass" type="password" placeholder="Jelszó">
<button onclick="login()">Belépés</button>
<span id="loginstate" class="small">Nincs bejelentkezve.</span></div>

<div class="card"><h2>Kérdezz magyarul</h2>
<input id="q" class="wide" placeholder="Pl. A fürdő kivételével novemberben ne az őrzést, hanem az energiát vizsgáld!">
<button onclick="ask()">Küldés</button>
<div id="log">A válasz itt jelenik meg.</div></div>

<div class="card"><h2>Térkép</h2>
<canvas id="map" width="860" height="320"></canvas>
<button onclick="loadMap()">Térkép betöltése</button>
<span id="mapstate" class="small"></span></div>

<div class="card"><h2>Adatimport</h2>
<input id="file" type="file" accept=".csv,.xlsx">
<button onclick="importFile()">Feltöltés</button>
<div id="importstate" class="small"></div></div>

<div class="card"><h2>Terepi esemény</h2>
<select id="site"><option value="sarkany-furdo">Sárkány Fürdő</option>
<option value="kemping">Kemping</option>
<option value="muvelodesi-haz">Művelődési ház</option></select>
<input id="summary" class="wide" placeholder="Mi történt? Pl. Vízszivárgás a vizesblokknál">
<button onclick="frontline()">Esemény rögzítése</button>
<button onclick="brief()">Reggeli helyzetkép</button></div>

<script>
let token=null;
const log=t=>document.getElementById('log').textContent=t;
async function api(path,method='POST',body=null){
  const r=await fetch(path,{method,headers:{'Content-Type':'application/json',
    ...(token?{'Authorization':'Bearer '+token}:{})},
    body:body?JSON.stringify(body):null});
  return [r.status, await r.json()];
}
async function login(){
  const [s,d]=await api('/api/login','POST',
    {user:document.getElementById('user').value,
     password:document.getElementById('pass').value});
  if(s===200){token=d.token;document.getElementById('loginstate').textContent='Bejelentkezve.';loadMap();}
  else document.getElementById('loginstate').textContent=d.question_hu||'Sikertelen belépés.';
}
async function ask(){
  if(!token){log('Előbb jelentkezz be.');return;}
  log('Dolgozom…');
  const [s,d]=await api('/api/ask','POST',{sentence:document.getElementById('q').value});
  log(d.report_hu||d.question_hu||JSON.stringify(d,null,2));
}
async function loadMap(){
  if(!token)return;
  const [s,d]=await api('/api/map','GET');
  const c=document.getElementById('map'),x=c.getContext('2d');
  x.clearRect(0,0,c.width,c.height);
  const pts=d.features.map(f=>f.geometry.coordinates);
  if(!pts.length){document.getElementById('mapstate').textContent='Nincs koordináta.';return;}
  const lons=pts.map(p=>p[0]),lats=pts.map(p=>p[1]);
  const minx=Math.min(...lons),maxx=Math.max(...lons),miny=Math.min(...lats),maxy=Math.max(...lats);
  x.fillStyle='#7fb0ff';x.font='15px system-ui';
  d.features.forEach(f=>{
    const [lon,lat]=f.geometry.coordinates;
    const px=60+(lon-minx)/((maxx-minx)||1)*(c.width-160);
    const py=c.height-50-(lat-miny)/((maxy-miny)||1)*(c.height-100);
    x.beginPath();x.arc(px,py,9,0,7);x.fill();
    x.fillText(f.properties.name,px+14,py+5);
  });
  document.getElementById('mapstate').textContent=d.features.length+' telephely a térképen.';
}
async function importFile(){
  if(!token){log('Előbb jelentkezz be.');return;}
  const f=document.getElementById('file').files[0];
  if(!f)return;
  const buf=await f.arrayBuffer();
  let bin='';new Uint8Array(buf).forEach(b=>bin+=String.fromCharCode(b));
  const [s,d]=await api('/api/import','POST',
    {file_name:f.name,content_base64:btoa(bin)});
  document.getElementById('importstate').textContent=
    'Tárolt sorok: '+(d.stored??'-')+' Karantén: '+((d.quarantine_hu||[]).join(' ')||'nincs');
}
async function frontline(){
  if(!token){log('Előbb jelentkezz be.');return;}
  const [s,d]=await api('/api/frontline/event','POST',
    {site:document.getElementById('site').value,
     summary:document.getElementById('summary').value});
  log(s===200?('Esemény rögzítve: '+d.incident+', feladat: '+d.task):(d.question_hu||'Hiba'));
}
async function brief(){
  if(!token){log('Előbb jelentkezz be.');return;}
  const [s,d]=await api('/api/frontline/brief','GET');
  log(d.brief_hu||d.question_hu||'Hiba');
}
</script></main></body></html>
"""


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
