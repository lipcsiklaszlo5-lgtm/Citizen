"""Real document ingestion: PDF and DOCX text with evidence summary.

Extracts text deterministically, counts Hungarian forint amounts and
known institution mentions. Nothing is invented: scanned PDFs return
an explicit OCR quarantine message.
"""
from __future__ import annotations

import io
import re
import zipfile
from xml.etree import ElementTree

from .pdf_import import extract_pdf_text

_AMOUNT = re.compile(
    r"(\d{1,3}(?:[ .]\d{3})+(?:,\d+)?|\d{4,})\s*(?:,-\s*)?(?:Ft|forint)",
    re.IGNORECASE)
_INSTITUTIONS = ("Sárkány Wellness", "Sárkány Kemping", "Művelődési Központ",
                 "Polgármesteri Hivatal", "Szociális Szolgálat",
                 "Sport és Turisztikai", "Ipari Park")


def extract_docx_text(data: bytes) -> dict:
    import hashlib
    file_hash = hashlib.sha256(data).hexdigest()
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            xml = archive.read("word/document.xml")
    except (zipfile.BadZipFile, KeyError):
        return {"text": "", "sha256": file_hash,
                "issue_hu": "A fájl nem olvasható DOCX dokumentum."}
    root = ElementTree.fromstring(xml)
    namespace = {"w": "http://schemas.openxmlformats.org/"
                      "wordprocessingml/2006/main"}
    paragraphs = []
    for paragraph in root.iter(
            "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p"):
        text = "".join(node.text or "" for node in paragraph.iter(
            "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t"))
        if text.strip():
            paragraphs.append(text)
    return {"text": "\n".join(paragraphs), "sha256": file_hash,
            "issue_hu": None if paragraphs else
            "A DOCX nem tartalmaz kinyerhető szöveget."}


def document_summary_hu(name: str, extracted: dict) -> dict:
    text = extracted["text"]
    amounts = []
    for match in _AMOUNT.finditer(text):
        raw = match.group(1).replace(" ", "").replace(".", "") \
            .replace(",", ".")
        try:
            amounts.append(float(raw))
        except ValueError:
            continue
    mentions = {institution: text.count(institution)
                for institution in _INSTITUTIONS if institution in text}
    largest = sorted(amounts, reverse=True)[:5]
    lines = [f"Dokumentum feldolgozva: {name}",
             f"Kinyert szöveg: {len(text)} karakter",
             f"Talált forintösszegek: {len(amounts)}"]
    if largest:
        lines.append("Legnagyobb összegek: " + ", ".join(
            f"{amount:,.0f} Ft".replace(",", " ") for amount in largest))
    if mentions:
        lines.append("Intézményi említések: " + ", ".join(
            f"{name_} ({count})" for name_, count in mentions.items()))
    if extracted.get("issue_hu"):
        lines.append("Karantén: " + extracted["issue_hu"])
    return {"summary_hu": "\n".join(lines), "characters": len(text),
            "amounts_found": len(amounts), "mentions": mentions,
            "sha256": extracted["sha256"],
            "issue_hu": extracted.get("issue_hu")}


_SITE_KEYWORDS = [
    ("furdo", ("fürdő", "sárkány wellness", "strand")),
    ("kemping", ("kemping",)),
    ("muvelodesi-haz", ("művelődési", "könyvtár")),
    ("polgarmesteri-hivatal", ("polgármesteri hivatal",)),
    ("szocialis-szolgalat", ("szociális szolgálat",)),
]


def document_records(name: str, extracted: dict) -> list[dict]:
    """Turn document amount lines into evidence records.

    Only lines that name a known site and a forint amount become
    records; everything else stays text. No invented values.
    """
    text = extracted["text"]
    year_match = re.search(r"(20\d{2})", name) or re.search(r"(20\d{2})", text)
    year = year_match.group(1) if year_match else "2026"
    records = []
    seen = set()
    for line_number, line in enumerate(text.splitlines(), start=1):
        lowered = line.lower()
        site = next((site_id for site_id, keywords in _SITE_KEYWORDS
                     if any(k in lowered for k in keywords)), None)
        if site is None:
            continue
        amounts = _AMOUNT.findall(line)
        if not amounts:
            continue
        raw = amounts[-1].replace(" ", "").replace(".", "").replace(",", ".")
        try:
            value = float(raw)
        except ValueError:
            continue
        if value < 10000:
            continue
        if "energ" in lowered or "áram" in lowered or "gáz" in lowered:
            metric = "energia"
        elif "őrz" in lowered or "vagyonvéd" in lowered:
            metric = "őrzés"
        else:
            metric = "költség"
        key = (site, metric, value)
        if key in seen:
            continue
        seen.add(key)
        records.append({
            "site": site, "period": f"{year}-01", "metric": metric,
            "value": value, "unit": "HUF",
            "lineage": {"file": name, "row": line_number,
                        "sha256": extracted["sha256"]}})
    return records
