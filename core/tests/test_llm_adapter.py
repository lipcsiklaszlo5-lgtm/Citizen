import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from citizen.app import load_tenant
from citizen.language import parse_hu
from citizen.llm_adapter import LocalLlmProvider, LlmUnavailable, propose_with_guardrail
from citizen.task_engine import ClarificationNeeded

PROPOSAL = {"schema_version": 1, "intent": "analyze",
            "focus_metrics": ["energia"], "exclude_metrics": ["őrzés"],
            "include_sites": [], "exclude_sites": ["sarkany-furdo"],
            "period": {"from": "2026-11", "to": "2026-11"}}


class FakeModel(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        self.rfile.read(length)
        body = json.dumps({"choices": [{"message": {
            "content": json.dumps(PROPOSAL, ensure_ascii=False)}}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class TestLlmAdapter(unittest.TestCase):
    def setUp(self):
        self.server = HTTPServer(("127.0.0.1", 0), FakeModel)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.provider = LocalLlmProvider(port=self.server.server_port)
        self.tenant = load_tenant()

    def tearDown(self):
        self.server.shutdown()

    def test_proposal_passes_guardrail(self):
        sentence = ("A fürdő kivételével novemberben ne az őrzést, "
                    "hanem az energiát vizsgáld!")
        deterministic = parse_hu(sentence, self.tenant)
        result = propose_with_guardrail(
            self.provider, sentence, self.tenant, deterministic)
        self.assertEqual(result["focus_metrics"], ["energia"])

    def test_unavailable_model_is_clean_error(self):
        provider = LocalLlmProvider(port=9, timeout=1)
        with self.assertRaises(LlmUnavailable):
            provider.propose_taskspec("Vizsgáld az energiát!", self.tenant)


if __name__ == "__main__":
    unittest.main()
