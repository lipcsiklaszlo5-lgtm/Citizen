"""Entity resolution: the same site under many names, resolved safely.

Exact alias and identifier matches resolve automatically. Similarity
matches above threshold are proposals for human approval; approved
aliases are learned. Ambiguity is never guessed.
"""
from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher


def fold(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text.lower())
    stripped = "".join(c for c in normalized if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9 ]", " ", stripped).strip()


class EntityResolver:
    def __init__(self, entities: list[dict]):
        self.entities = entities
        self.learned: dict[str, str] = {}

    def learn(self, alias: str, entity_id: str):
        self.learned[fold(alias)] = entity_id

    def resolve(self, name: str) -> dict:
        folded = fold(name)
        if folded in self.learned:
            return {"status": "resolved", "entity_id": self.learned[folded],
                    "method": "learned_alias"}
        for entity in self.entities:
            names = [entity["name"]] + entity.get("aliases", [])
            if folded in {fold(n) for n in names}:
                return {"status": "resolved", "entity_id": entity["id"],
                        "method": "exact_alias"}
            if entity.get("address") and folded == fold(entity["address"]):
                return {"status": "resolved", "entity_id": entity["id"],
                        "method": "address"}
        scored = []
        for entity in self.entities:
            names = [entity["name"]] + entity.get("aliases", [])
            score = max(SequenceMatcher(None, folded, fold(n)).ratio()
                        for n in names)
            scored.append((score, entity["id"]))
        scored.sort(reverse=True)
        if scored and scored[0][0] >= 0.82 and (
                len(scored) == 1 or scored[0][0] - scored[1][0] >= 0.08):
            return {"status": "proposal", "entity_id": scored[0][1],
                    "score": round(scored[0][0], 3),
                    "method": "similarity_needs_approval"}
        return {"status": "unresolved", "entity_id": None,
                "method": "ambiguous_or_unknown"}
