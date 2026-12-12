"""Built-in Data Engineer: messy CSV/XLSX in, quarantined truth out.

Rules: never silently fix data. Conflicts, duplicates, missing periods
and unknown units go to quarantine with a precise Hungarian issue list.
Every loaded value keeps lineage: file name, row number, file SHA-256.
Personal identifiers are dropped at the gate (PII Guard).
"""
from __future__ import annotations

import csv
import hashlib
import math
import io
import re
import zipfile
from dataclasses import dataclass, field
from xml.etree import ElementTree

COLUMN_ALIASES = {
    "site": ["telephely", "létesítmény", "intezmény", "intézmény", "site", "location"],
    "period": ["időszak", "idoszak", "hónap", "honap", "period", "month"],
    "metric": ["mutató", "mutato", "metric", "tétel", "tetel"],
    "value": ["érték", "ertek", "összeg", "osszeg", "value", "amount", "fogyasztás", "fogyasztas"],
    "unit": ["mértékegység", "mertekegyseg", "egység", "egyseg", "unit"],
}
PII_COLUMNS = {"név", "nev", "name", "személy", "szemely", "email", "e-mail",
               "telefon", "phone", "lakcím", "lakcim", "adóazonosító", "taj"}
UNIT_FACTORS = {  # to canonical unit
    "ft": ("HUF", 1), "huf": ("HUF", 1), "ezer ft": ("HUF", 1000),
    "ezerft": ("HUF", 1000), "millió ft": ("HUF", 1_000_000),
    "kwh": ("kWh", 1), "mwh": ("kWh", 1000),
    "m3": ("m3", 1), "m³": ("m3", 1),
    "perc": ("minute", 1), "óra": ("minute", 60), "ora": ("minute", 60),
    "db": ("count", 1),
}


@dataclass
class ImportResult:
    records: list = field(default_factory=list)
    quarantine: list = field(default_factory=list)
    dropped_pii_columns: list = field(default_factory=list)
    file_name: str = ""
    file_hash: str = ""

    @property
    def issue_list_hu(self) -> list[str]:
        return [q["issue_hu"] for q in self.quarantine]


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", str(text).strip().lower())


PII_TOKENS = {"nev", "email", "telefon", "telefonszam", "lakcim", "taj",
              "adoazonosito", "szemely"}


def _is_pii_header(header: str) -> bool:
    folded = header.lower().translate(str.maketrans(
        "áéíóöőúüű", "aeiooouuu"))
    tokens = set(re.split(r"[^a-z]+", folded)) - {""}
    return bool(tokens & PII_TOKENS) or _norm(header) in PII_COLUMNS


def _map_columns(headers: list[str]) -> tuple[dict, list[str]]:
    mapping, dropped = {}, []
    for header in headers:
        key = _norm(header)
        if _is_pii_header(header):
            dropped.append(header)
            continue
        for canonical, aliases in COLUMN_ALIASES.items():
            if key == canonical or key in aliases:
                mapping[header] = canonical
                break
    return mapping, dropped


def _parse_number(raw) -> float | None:
    if raw is None:
        return None
    text = str(raw).strip().replace("\u00a0", "").replace(" ", "")
    if not text:
        return None
    if "," in text and "." in text:  # 1.234,56 Hungarian format
        text = text.replace(".", "").replace(",", ".")
    elif "," in text:
        text = text.replace(",", ".")
    try:
        value = float(text)
    except ValueError:
        return None
    return value if math.isfinite(value) else None  # nan/inf never load


def import_rows(rows: list[dict], file_name: str, file_bytes: bytes,
                number_format: str = "hu") -> ImportResult:
    result = ImportResult(file_name=file_name,
                          file_hash=hashlib.sha256(file_bytes).hexdigest())
    if not rows:
        result.quarantine.append({"row": 0, "issue_hu": "A fájl üres."})
        return result
    mapping, dropped = _map_columns(list(rows[0].keys()))
    result.dropped_pii_columns = dropped
    if len(mapping) != len(set(mapping.values())):
        result.quarantine.append({
            "row": 0,
            "issue_hu": "Két oszlop ugyanarra a mezőre mutat; nem tippelünk, "
                        "melyik az igazi."})
        return result
    missing = {"site", "period", "value"} - set(mapping.values())
    if missing:
        result.quarantine.append({
            "row": 0,
            "issue_hu": f"Hiányzó kötelező oszlop: {', '.join(sorted(missing))}."})
        return result
    seen: dict[tuple, tuple[int, float]] = {}
    for index, raw in enumerate(rows, start=2):  # row 1 is the header
        row = {mapping[k]: v for k, v in raw.items() if k in mapping}
        site, period = _norm(row.get("site", "")), str(row.get("period", "")).strip()
        metric = _norm(row.get("metric", "value")) or "value"
        lineage = {"file": file_name, "row": index, "sha256": result.file_hash}
        raw_value = str(row.get("value", "")).strip()
        if number_format == "hu" and re.fullmatch(r"-?\d{1,3}(\.\d{3})+", raw_value):
            # "1.234" is 1234 in Hungarian notation and 1.234 in English;
            # guessing wrong is a 1000x error, so quarantine it.
            result.quarantine.append({"row": index, "lineage": lineage,
                "issue_hu": f"{index}. sor: kétértelmű számformátum "
                            f"('{raw_value}'); írd így: 1 234 vagy 1,234."})
            continue
        value = _parse_number(row.get("value"))
        unit_raw = _norm(row.get("unit", "")) or None
        period_ok = bool(re.fullmatch(r"\d{4}-\d{2}", period)) and \
            1 <= int(period[5:7]) <= 12
        if not site or not period_ok:
            result.quarantine.append({"row": index, "lineage": lineage,
                "issue_hu": f"{index}. sor: hiányzó telephely vagy hibás időszak ('{period}')."})
            continue
        if value is None:
            result.quarantine.append({"row": index, "lineage": lineage,
                "issue_hu": f"{index}. sor: értelmezhetetlen érték ('{row.get('value')}')."})
            continue
        if unit_raw is not None and unit_raw not in UNIT_FACTORS:
            result.quarantine.append({"row": index, "lineage": lineage,
                "issue_hu": f"{index}. sor: ismeretlen mértékegység ('{unit_raw}')."})
            continue
        unit, factor = UNIT_FACTORS.get(unit_raw, (None, 1))
        key = (site, period, metric)
        if key in seen:
            first_row, first_value = seen[key]
            if value * factor == first_value:
                issue = (f"{index}. sor: pontos duplikátum, ugyanaz az érték "
                         f"már szerepelt a {first_row}. sorban; egyszer számoljuk.")
            else:
                issue = (f"{index}. sor: ELLENTMONDÁS, ugyanarra a "
                         f"telephely/időszak/mutatóra két érték érkezett "
                         f"({first_value:g} a {first_row}. sorban, "
                         f"{value * factor:g} itt). Emberi döntés kell, "
                         f"nem választunk csendben.")
            result.quarantine.append({"row": index, "lineage": lineage,
                                      "issue_hu": issue})
            continue
        seen[key] = (index, value * factor)
        result.records.append({
            "site": site, "period": period, "metric": metric,
            "value": value * factor, "unit": unit, "lineage": lineage})
    return result


def import_csv(file_name: str, data: bytes) -> ImportResult:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        # Hungarian Excel exports are often windows-1250; decoding those
        # as UTF-8 with replacement would silently mangle site names.
        text = data.decode("cp1250", errors="replace")
    sample = text[:2048]
    delimiter = ";" if sample.count(";") >= sample.count(",") else ","
    rows = list(csv.DictReader(io.StringIO(text), delimiter=delimiter))
    return import_rows(rows, file_name, data)


def _column_index(cell_ref: str) -> int | None:
    match = re.match(r"([A-Z]+)\d+", cell_ref or "")
    if not match:
        return None
    index = 0
    for char in match.group(1):
        index = index * 26 + (ord(char) - ord("A") + 1)
    return index - 1


def import_xlsx(file_name: str, data: bytes) -> ImportResult:
    """Minimal XLSX reader (stdlib only): first sheet, shared strings.

    Cells are placed by their column reference (e.g. C5), because Excel
    omits empty cells from the XML; appending cells in order would shift
    values into the wrong columns without any error.
    """
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = archive.namelist()
            shared = []
            if "xl/sharedStrings.xml" in names:
                root_el = ElementTree.fromstring(archive.read("xl/sharedStrings.xml"))
                for item in root_el.findall("m:si", ns):
                    shared.append("".join(t.text or "" for t in item.iter(
                        "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t")))
            sheet_name = "xl/worksheets/sheet1.xml"
            if sheet_name not in names:
                candidates = sorted(n for n in names
                                    if n.startswith("xl/worksheets/")
                                    and n.endswith(".xml"))
                if not candidates:
                    raise ValueError("nincs munkalap")
                sheet_name = candidates[0]
            sheet = ElementTree.fromstring(archive.read(sheet_name))
    except Exception as error:  # corrupt zip/XML: quarantine, never crash
        result = ImportResult(file_name=file_name,
                              file_hash=hashlib.sha256(data).hexdigest())
        result.quarantine.append({
            "row": 0,
            "issue_hu": f"A fájl nem olvasható XLSX-ként ({error})."})
        return result
    grid = []
    for row_el in sheet.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}row"):
        cells: list[str] = []
        for cell in row_el.findall("m:c", ns):
            value_el = cell.find("m:v", ns)
            inline = cell.find("m:is/m:t", ns)
            if inline is not None:
                value = inline.text or ""
            elif value_el is None:
                value = ""
            elif cell.get("t") == "s":
                try:
                    value = shared[int(value_el.text)]
                except (ValueError, IndexError):
                    value = ""
            else:
                value = value_el.text
            column = _column_index(cell.get("r", ""))
            if column is None:
                column = len(cells)
            while len(cells) <= column:
                cells.append("")
            cells[column] = value
        grid.append(cells)
    if not grid:
        return import_rows([], file_name, data, number_format="canonical")
    headers = grid[0]
    rows = [dict(zip(headers, row + [""] * (len(headers) - len(row))))
            for row in grid[1:] if any(str(c).strip() for c in row)]
    return import_rows(rows, file_name, data, number_format="canonical")
