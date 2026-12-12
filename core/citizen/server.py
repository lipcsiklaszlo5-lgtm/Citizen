"""Minimal local server: chat UI + map placeholder + /api/ask.

Standard library only. Run: python3 -m citizen.server
Then open http://127.0.0.1:8765
"""
from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .app import ask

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

    def do_GET(self):
        if self.path not in ("/", "/index.html"):
            self._send(404, b'{"error": "not found"}', "application/json")
            return
        self._send(200, PAGE.encode("utf-8"), "text/html; charset=utf-8")

    def do_POST(self):
        if self.path != "/api/ask":
            self._send(404, b'{"error": "not found"}', "application/json")
            return
        try:
            length = int(self.headers.get("Content-Length", 0))
        except ValueError:
            length = -1
        if length < 0 or length > 65536:
            self._send(413, b'{"error": "request too large"}',
                       "application/json")
            return
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
            sentence = payload["sentence"]
            if not isinstance(sentence, str) or len(sentence) > 4000:
                raise ValueError("sentence must be a short string")
        except (ValueError, KeyError, TypeError):
            body = json.dumps(
                {"status": "clarification",
                 "question_hu": "Nem értettem a kérést. Írd le magyarul, "
                                "egy mondatban, mit vizsgáljak!"},
                ensure_ascii=False).encode("utf-8")
            self._send(400, body, "application/json; charset=utf-8")
            return
        result = ask(sentence)
        body = json.dumps(result, ensure_ascii=False).encode("utf-8")
        self._send(200, body, "application/json; charset=utf-8")

    def log_message(self, *args):
        pass


def main():
    server = ThreadingHTTPServer(("127.0.0.1", 8765), Handler)
    print("Citizen fut: http://127.0.0.1:8765 (Ctrl+C leállítja)")
    server.serve_forever()


if __name__ == "__main__":
    main()
