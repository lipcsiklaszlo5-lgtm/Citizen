"""Security markings: classification, clearance and purpose checks.

Every record carries a marking. A role sees a record only if its
clearance covers the marking and the declared purpose is allowed.
Filtering is silent in count but never silent in audit: the caller
receives how many records were withheld.
"""
from __future__ import annotations

LEVELS = {"public": 0, "internal": 1, "finance_restricted": 2,
          "security_confidential": 3, "pii_masked": 3}
ROLE_CLEARANCE = {
    "polgarmester": 3, "rendszergazda": 3, "ugyvezeto": 3,
    "intezmenyvezeto": 2, "telephelyvezeto": 2, "karbantarto": 1,
    "szolgaltato": 1,
}
PURPOSE_ALLOWED = {
    "public": {"elemzes", "jelentes", "uzemeltetes", "audit"},
    "internal": {"elemzes", "jelentes", "uzemeltetes", "audit"},
    "finance_restricted": {"elemzes", "jelentes", "audit"},
    "security_confidential": {"uzemeltetes", "audit"},
    "pii_masked": {"audit"},
}


def marking_for_metric(metric: str) -> str:
    if metric in ("őrzés", "biztonsag"):
        return "security_confidential"
    if metric in ("kintlévőség", "hatralek", "bevétel", "költség"):
        return "finance_restricted"
    return "internal"


def filter_records(records: list[dict], role: str,
                   purpose: str = "elemzes") -> dict:
    clearance = ROLE_CLEARANCE.get(role, 0)
    visible, withheld = [], 0
    for record in records:
        marking = record.get("marking") or marking_for_metric(
            record.get("metric", ""))
        if LEVELS.get(marking, 1) <= clearance and \
                purpose in PURPOSE_ALLOWED.get(marking, set()):
            visible.append(record)
        else:
            withheld += 1
    return {"records": visible, "withheld": withheld}
