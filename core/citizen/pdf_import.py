"""Minimal PDF text extraction (stdlib only).

Handles text-based PDFs with FlateDecode streams. Scanned/image PDFs
produce an explicit quarantine message instead of silent empty data;
OCR is a later, replaceable layer.
"""
from __future__ import annotations

import hashlib
import re
import zlib


def extract_pdf_text(data: bytes) -> dict:
    file_hash = hashlib.sha256(data).hexdigest()
    if not data.startswith(b"%PDF"):
        return {"text": "", "sha256": file_hash,
                "issue_hu": "A fájl nem PDF formátumú."}
    texts = []
    for match in re.finditer(rb"stream\r?\n(.*?)endstream", data, re.S):
        raw = match.group(1).strip(b"\r\n")
        try:
            content = zlib.decompress(raw)
        except zlib.error:
            content = raw
        for literal in re.findall(rb"\((?:\\.|[^()\\])*\)\s*Tj", content):
            inner = literal[1:literal.rindex(b")")]
            inner = inner.replace(b"\\(", b"(").replace(b"\\)", b")") \
                         .replace(b"\\\\", b"\\")
            texts.append(inner.decode("latin-1"))
        for array in re.findall(rb"\[(.*?)\]\s*TJ", content, re.S):
            parts = re.findall(rb"\((?:\\.|[^()\\])*\)", array)
            texts.append("".join(
                p[1:-1].decode("latin-1") for p in parts))
    text = "\n".join(t for t in texts if t.strip())
    if not text:
        return {"text": "", "sha256": file_hash,
                "issue_hu": "A PDF-ből nem nyerhető ki szöveg (valószínűleg "
                            "szkennelt kép). OCR-réteg szükséges, az adatot "
                            "nem találjuk ki."}
    return {"text": text, "sha256": file_hash, "issue_hu": None}
