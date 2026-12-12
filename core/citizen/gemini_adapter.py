"""Gemini API provider behind a privacy bastion.

Only the user's sentence ever leaves the machine, and only after
scrubbing: e-mails, phone numbers and long digit sequences are
removed, tenant site names become opaque codes (mapped back locally),
and no imported data, records, files or user identity are attached.
The model proposes a TaskSpec; schema validation and the
deterministic guardrail decide. Opt-in only, via environment.
"""
from __future__ import annotations

import http.client
import json
import os
import re
import ssl
from datetime import date
from pathlib import Path
import time

from .contracts import ContractError, validate
from .llm_adapter import SYSTEM, LlmUnavailable

HOST = "generativelanguage.googleapis.com"


def scrub_sentence(sentence: str, tenant: dict) -> tuple[str, dict]:
    """Remove identifiers; replace site names with opaque codes."""
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "[email]", sentence)
    text = re.sub(r"(?:\+36|06)[\s-]?\d{1,2}[\s-]?\d{3}[\s-]?\d{3,4}",
                  "[telefon]", text)
    text = re.sub(r"\b\d{7,}\b", "[szam]", text)
    mapping: dict[str, str] = {}
    for index, site in enumerate(tenant.get("sites", []), start=1):
        code = f"TELEPHELY_{index}"
        for name in [site["name"]] + site.get("aliases", []):
            pattern = re.compile(re.escape(name), re.IGNORECASE)
            if pattern.search(text):
                text = pattern.sub(code, text)
                mapping[code] = site["id"]
    return text, mapping


def _load_user_env() -> None:
    """Load ~/.config/citizen/env (KEY=VALUE lines) if present.

    The file lives outside the repository, is never committed, and
    existing environment variables always win.
    """
    path = Path.home() / ".config" / "citizen" / "env"
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


class GeminiProvider:
    def __init__(self, api_key: str, model: str = "gemini-2.5-flash",
                 timeout: float = 20.0):
        if not api_key:
            raise ValueError("Gemini API kulcs hiányzik")
        self.api_key, self.model, self.timeout = api_key, model, timeout

    @classmethod
    def from_env(cls) -> "GeminiProvider | None":
        _load_user_env()
        if os.environ.get("CITIZEN_LLM_PROVIDER") != "gemini":
            return None
        key = os.environ.get("CITIZEN_GEMINI_API_KEY", "")
        if not key:
            return None
        return cls(key, model=os.environ.get(
            "CITIZEN_GEMINI_MODEL", "gemini-2.5-flash"))

    def propose_taskspec(self, sentence: str, tenant: dict) -> dict:
        scrubbed, mapping = scrub_sentence(sentence, tenant)
        codes = ", ".join(mapping) or "nincs"
        body = {
            "system_instruction": {"parts": [{"text": SYSTEM}]},
            "contents": [{"parts": [{"text":
                f"Mai dátum: {date.today().isoformat()}. Telephelykódok: {codes}. Mondat: {scrubbed}"}]}],
            "generationConfig": {
                "temperature": 0, "maxOutputTokens": 300,
                "responseMimeType": "application/json",
            },
        }
        connection = http.client.HTTPSConnection(
            HOST, timeout=self.timeout, context=ssl.create_default_context())
        try:
            connection.request(
                "POST",
                f"/v1beta/models/{self.model}:generateContent",
                json.dumps(body, ensure_ascii=False).encode("utf-8"),
                {"Content-Type": "application/json",
                 "x-goog-api-key": self.api_key})
            response = connection.getresponse()
            raw = response.read(131072)
        except OSError as error:
            raise LlmUnavailable(f"Gemini nem elérhető: {error}")
        finally:
            connection.close()
        if response.status == 429:
            raise LlmUnavailable(
                "Gemini HTTP 429: kvóta/rate limit. Várj, vagy használj "
                "--delay kapcsolót, illetve fizetős projektet.")
        if response.status != 200:
            raise LlmUnavailable(f"Gemini HTTP {response.status}")
        try:
            payload = json.loads(raw)
            content = payload["candidates"][0]["content"]["parts"][0]["text"]
            proposal = json.loads(content)
            if "clarification" in proposal:
                from .task_engine import ClarificationNeeded
                raise ClarificationNeeded(str(proposal["clarification"]))
            for field in ("include_sites", "exclude_sites"):
                proposal[field] = [mapping.get(code, code)
                                   for code in proposal.get(field, [])]
            validate("taskspec", proposal)
        except (ValueError, KeyError, IndexError, TypeError, ContractError) as error:
            raise LlmUnavailable(f"Érvénytelen Gemini-javaslat: {error}")
        if proposal.get("intent") == "action":
            raise LlmUnavailable("A modell módosítást javasolt, elutasítva.")
        return proposal
