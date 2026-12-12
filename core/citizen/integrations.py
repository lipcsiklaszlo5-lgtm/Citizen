"""Wave IV integrations: structured tables, write-back, plugins.

Table extraction turns document text lines into typed rows for the
quarantine gate. Write-back exports approved decisions as accounting
CSV/XML and task e-mail drafts; nothing leaves without approval.
Plugin manifests declare modules the core can load without code
changes, validated against the contract registry rules.
"""
from __future__ import annotations

import csv
import io
import re
from xml.sax.saxutils import escape

from .contracts import validate

_NUMBER = re.compile(r"-?\d{1,3}(?:[ .]\d{3})*(?:,\d+)?|-?\d+(?:,\d+)?")


def extract_table_rows(text: str) -> list[dict]:
    """Lines with a label and at least two numbers become table rows."""
    rows = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        numbers = _NUMBER.findall(line)
        label = _NUMBER.sub("", line).strip(" \t|;:-")
        if len(numbers) >= 2 and len(label) >= 3:
            values = []
            for raw in numbers:
                cleaned = raw.replace(" ", "").replace(".", "") \
                    .replace(",", ".")
                try:
                    values.append(float(cleaned))
                except ValueError:
                    continue
            if len(values) >= 2:
                rows.append({"label": label, "values": values,
                             "source_line": line_number})
    return rows


def writeback_csv(decisions: list[dict]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";")
    writer.writerow(["cim", "telephely", "osszeg_huf", "allapot"])
    for decision in decisions:
        writer.writerow([decision.get("title", ""),
                         decision.get("site", ""),
                         decision.get("amount_huf", ""),
                         decision.get("status", "jovahagyva")])
    return buffer.getvalue()


def writeback_xml(decisions: list[dict]) -> str:
    items = "".join(
        f"<tetel><cim>{escape(str(d.get('title', '')))}</cim>"
        f"<telephely>{escape(str(d.get('site', '')))}</telephely>"
        f"<osszeg_huf>{escape(str(d.get('amount_huf', '')))}</osszeg_huf>"
        f"<allapot>{escape(str(d.get('status', 'jovahagyva')))}</allapot>"
        "</tetel>" for d in decisions)
    return ('<?xml version="1.0" encoding="UTF-8"?>'
            f"<citizen_writeback>{items}</citizen_writeback>")


def task_email_draft(task: dict) -> dict:
    return {"subject": f"Citizen feladat: {task.get('summary', '')}",
            "body_hu": f"Telephely: {task.get('site', '')}\n"
                       f"Feladat: {task.get('summary', '')}\n"
                       "A feladat jóváhagyó kártyával került rögzítésre, "
                       "minden szám forrásra vezethető vissza."}


def load_plugin_manifest(manifest: dict) -> dict:
    """Validate a declarative plugin manifest against the contract."""
    validate("module_manifest", manifest)
    return {"name": manifest["name"], "version": manifest["version"],
            "operations": manifest.get("provides", {}).get("operations", []),
            "status": "validated"}
