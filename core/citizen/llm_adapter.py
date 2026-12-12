"""Replaceable local LLM adapter (Qwen first), guardrailed by design.

Loopback only, OpenAI-compatible /v1/chat/completions (llama.cpp
server). The model proposes a TaskSpec JSON; it never calculates,
never writes report text, and its proposal must pass schema
validation plus the deterministic guardrail before use. If the model
is absent, slow or wrong, the deterministic parser stands.
"""
from __future__ import annotations

import http.client
import json
import os
from datetime import date

from .contracts import ContractError, validate
from .language import guardrail_llm_proposal
from .task_engine import ClarificationNeeded

SYSTEM = (
    "Magyar feladatot értelmezel. Kizárólag JSON-t adj vissza. "
    "Ha a kérés irreleváns, hiányos (nincs mutató vagy időszak), vagy "
    "adatmódosítást kér, ezt add vissza: {\"clarification\": \"magyar kérdés\"}. "
    "Egyébként TaskSpec: schema_version=1, intent, focus_metrics, "
    "exclude_metrics, include_sites, exclude_sites, period {from,to} "
    "YYYY-MM formában, parameters. Intent: vizsgáld/mutasd/mennyi/"
    "ellenőrizd/hasonlítsd = analyze; jelentés/összefoglaló = report; "
    "szimulálj/mi lenne ha = simulate. Mutatók: energia, őrzés, "
    "karbantartás, költség, bevétel. Az energiaköltség egyetlen mutató: "
    "energia, nem energia+költség. Szimulációnál parameters.change_percent "
    "kötelező: vágás/csökkentés negatív, növekedés pozitív szám. "
    "Tagadást és kivételt tarts tiszteletben. Dátumot ne találj ki: "
    "év nélküli hónap a megadott mai dátum évéhez tartozik, tavaly = "
    "előző év, elmúlt hónap = a mai dátum előtti hónap. "
    "Számítást ne végezz."
)


class LlmUnavailable(Exception):
    pass


class LocalLlmProvider:
    def __init__(self, port: int = 8080, model: str = "qwen3-4b",
                 timeout: float = 30.0):
        if not 1 <= port <= 65535:
            raise ValueError("invalid port")
        self.port, self.model, self.timeout = port, model, timeout

    @classmethod
    def from_env(cls) -> "LocalLlmProvider | None":
        port = os.environ.get("CITIZEN_LLM_PORT")
        if not port:
            return None
        return cls(port=int(port),
                   model=os.environ.get("CITIZEN_LLM_MODEL", "qwen3-4b"))

    def propose_taskspec(self, sentence: str, tenant: dict) -> dict:
        body = {
            "model": self.model, "temperature": 0, "max_tokens": 220,
            "stream": False,
            "messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": f"Mai dátum: {date.today().isoformat()}. Mondat: {sentence}"},
            ],
            "response_format": {"type": "json_object"},
        }
        connection = http.client.HTTPConnection(
            "127.0.0.1", self.port, timeout=self.timeout)
        try:
            connection.request(
                "POST", "/v1/chat/completions",
                json.dumps(body, ensure_ascii=False).encode("utf-8"),
                {"Content-Type": "application/json"})
            response = connection.getresponse()
            raw = response.read(65536)
        except OSError as error:
            raise LlmUnavailable(f"Helyi modell nem elérhető: {error}")
        finally:
            connection.close()
        if response.status != 200:
            raise LlmUnavailable(f"Modell HTTP {response.status}")
        try:
            content = json.loads(raw)["choices"][0]["message"]["content"]
            proposal = json.loads(content)
            if "clarification" in proposal:
                raise ClarificationNeeded(str(proposal["clarification"]))
            validate("taskspec", proposal)
        except (ValueError, KeyError, IndexError, TypeError, ContractError) as error:
            raise LlmUnavailable(f"Érvénytelen modell-javaslat: {error}")
        if proposal.get("intent") == "action":
            raise LlmUnavailable("A modell módosítást javasolt, elutasítva.")
        return proposal


def propose_with_guardrail(provider, sentence: str, tenant: dict,
                           deterministic: dict) -> dict:
    proposal = provider.propose_taskspec(sentence, tenant)
    return guardrail_llm_proposal(proposal, deterministic)
