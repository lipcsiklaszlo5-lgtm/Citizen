"""Sovereign Hungarian language interface.

Deterministic parser first: negation ('ne X, hanem Y'), exclusion
('X kivételével'), site aliases from the tenant, metric keywords,
month names. An optional LLM provider may propose a TaskSpec, but a
deterministic guardrail validates it against exclusions and scope;
the LLM never calculates and never writes report text.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date
from typing import Protocol

from .contracts import ContractError, validate
from .task_engine import ClarificationNeeded

# Folded word stems per metric. Matching is per word (longest stem wins),
# so "energiakoltseget" is energia only (not also koltseg) and
# "hibatlan" is not karbantartas.
METRIC_STEMS = {
    "energia": ["energiakoltseg", "energia", "fogyasztas", "rezsi"],
    "őrzés": ["vagyonvedelem", "orzes", "porta"],
    "karbantartás": ["karbantartas", "hiba"],
    "költség": ["koltseg", "kiadas"],
    "bevétel": ["arbevetel", "bevetel"],
}
_METRIC_EXCLUSIONS = {"hibatlan", "portal", "koltsegvetes"}


def _metrics_in(folded_text: str) -> set:
    found = set()
    for word in re.findall(r"[a-z]+", folded_text):
        if any(word.startswith(bad) for bad in _METRIC_EXCLUSIONS):
            continue
        best = None
        for metric, stems in METRIC_STEMS.items():
            for stem in stems:
                if word.startswith(stem) and (best is None or len(stem) > best[0]):
                    best = (len(stem), metric)
        if best:
            found.add(best[1])
    return found


MONTHS = {"január": 1, "február": 2, "március": 3, "április": 4, "május": 5,
          "június": 6, "július": 7, "augusztus": 8, "szeptember": 9,
          "október": 10, "november": 11, "december": 12}


def _fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text.lower())
                   if not unicodedata.combining(c))


class LlmProvider(Protocol):
    """Replaceable LLM: Hungarian sentence in, TaskSpec proposal out."""

    def propose_taskspec(self, sentence: str, tenant: dict) -> dict: ...


def parse_hu(sentence: str, tenant: dict, year: int | None = None,
             today: date | None = None) -> dict:
    if today is None and year is None:
        today = date.today()
    if year is None:
        year = today.year
    text = _fold(sentence)
    if any(w in text for w in ("torold", "modositsd", "ird at", "frissitsd az adat")):
        raise ClarificationNeeded(
            "Adatmódosítást csak jóváhagyó kártyával, pontos adatokkal "
            "rögzítek. Mit szeretnél módosítani, milyen értékre?")
    spec: dict = {"schema_version": 1, "intent": "analyze",
                  "focus_metrics": [], "exclude_metrics": [],
                  "include_sites": [], "exclude_sites": []}
    if any(w in text for w in ("jelentes", "osszefoglalo")):
        spec["intent"] = "report"
    if any(w in text for w in ("szimulal", "mi lenne", "csokkentes")):
        spec["intent"] = "simulate"
        if "koltsegvetes" in text or "vagas" in text:
            spec.setdefault("parameters", {})

    # Negation: "ne/nem az orzest, hanem az energiat"; also a bare
    # "nem az orzest vizsgald". "nem csak X, hanem Y" negates nothing.
    negated = set()
    if "nem csak" not in text:
        match = re.search(r"\b(?:ne|nem)\b(.+?)\bhanem\b", text)
        if match:
            negated = _metrics_in(match.group(1))
        else:
            match = re.search(r"\bnem\b((?:\s+\w+){1,4})", text)
            if match:
                negated = _metrics_in(match.group(1))
    for metric in METRIC_STEMS:
        if metric in _metrics_in(text):
            if metric in negated:
                spec["exclude_metrics"].append(metric)
            else:
                spec["focus_metrics"].append(metric)

    # Sites by name or alias; exclusion via "kivételével" near the mention.
    for site in tenant.get("sites", []):
        names = [site["name"]] + site.get("aliases", [])
        for name in names:
            folded = _fold(name)
            idx = text.find(folded)
            if idx == -1:
                continue
            window = text[max(0, idx - 30): idx + len(folded) + 30]
            if any(w in window for w in ("kivetelevel", "kiveve", "hagyd ki", "kihagyva", "nelkul")):
                if site["id"] not in spec["exclude_sites"]:
                    spec["exclude_sites"].append(site["id"])
            elif site["id"] not in spec["include_sites"]:
                spec["include_sites"].append(site["id"])
            break
    spec["include_sites"] = [s for s in spec["include_sites"]
                             if s not in spec["exclude_sites"]]

    # Months in sentence order; two months mean a range, never silently
    # drop the second one. "tavaly november" is last year, never silently
    # this year; "tavaly decembertől idén januárig" keeps both years.
    raw_hits = sorted((m.start(), MONTHS[name]) for name in MONTHS
                      for m in re.finditer(_fold(name), text))
    month_hits = []
    for pos, number in raw_hits:
        if month_hits and month_hits[-1][1] == number:
            continue
        window = text[max(0, pos - 24):pos]
        if "tavaly" in window:
            hit_year = year - 1
        elif "iden" in window:
            hit_year = year
        elif "tavaly" in text and "iden" not in text:
            hit_year = year - 1
        elif "tavaly" in text and "iden" in text:
            raise ClarificationNeeded(
                "A kérésben tavalyi és idei időszak is szerepel. "
                "Melyik hónap melyik évhez tartozik?")
        else:
            hit_year = year
        month_hits.append((hit_year, number))
    if month_hits:
        (start_year, start_month), (end_year, end_month) = (
            month_hits[0], month_hits[-1])
        if len(month_hits) > 1 and end_month < start_month \
                and end_year == start_year:
            end_year += 1
        spec["period"] = {"from": f"{start_year}-{start_month:02d}",
                          "to": f"{end_year}-{end_month:02d}"}
    elif "elmult honapban" in text or "mult honapban" in text:
        if today is None:
            raise ClarificationNeeded(
                "Melyik hónapra gondoltál pontosan?")
        prev_year = today.year - 1 if today.month == 1 else today.year
        prev_month = 12 if today.month == 1 else today.month - 1
        spec["period"] = {"from": f"{prev_year}-{prev_month:02d}",
                          "to": f"{prev_year}-{prev_month:02d}"}
    elif "ebben a honapban" in text:
        if today is None:
            raise ClarificationNeeded(
                "Melyik hónapra gondoltál pontosan?")
        spec["period"] = {"from": f"{today.year}-{today.month:02d}",
                          "to": f"{today.year}-{today.month:02d}"}
    elif any(w in text for w in ("osz", "tavasz", "nyar", "tel")):
        seasons = {"tavasz": (3, 5), "nyar": (6, 8), "osz": (9, 11),
                   "tel": (12, 2)}
        for name, (start_month, end_month) in seasons.items():
            if name in text:
                season_year = year - 1 if "tavaly" in text else year
                end_year = season_year + 1 if end_month < start_month \
                    else season_year
                spec["period"] = {
                    "from": f"{season_year}-{start_month:02d}",
                    "to": f"{end_year}-{end_month:02d}"}
                break
    elif "tavaly" in text:
        spec["period"] = {"from": f"{year - 1}-01", "to": f"{year - 1}-12"}

    # Simulation size ("10 százalékkal csökkentenénk") is a parameter,
    # never dropped silently.
    percent = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:%|szazalek)", text)
    if percent:
        value = float(percent.group(1).replace(",", "."))
        if "csokkent" in text or "vagas" in text:
            value = -value
        spec["parameters"] = {
            "change_percent": int(value) if value.is_integer() else value}
    explicit = re.findall(r"(\d{4})-(\d{2})", text)
    if explicit:
        periods = []
        for y, m in explicit:
            if not 1 <= int(m) <= 12:
                raise ClarificationNeeded(
                    f"Érvénytelen időszak: {y}-{m}. Melyik hónapra gondoltál?")
            periods.append(f"{y}-{m}")
        spec["period"] = {"from": periods[0], "to": periods[-1]}

    if not spec["focus_metrics"] and spec["intent"] == "simulate":
        spec["focus_metrics"] = ["energia"]
    if not spec["focus_metrics"]:
        raise ClarificationNeeded(
            "Melyik mutatót vizsgáljam: energiát, őrzést, karbantartást, "
            "költséget vagy bevételt?")
    if "period" not in spec:
        raise ClarificationNeeded("Melyik időszakra vonatkozik a kérés?")
    return validate("taskspec", spec)


def guardrail_llm_proposal(proposal: dict, deterministic: dict) -> dict:
    """Accept an LLM TaskSpec only if it respects deterministic exclusions."""
    try:
        validate("taskspec", proposal)
    except ContractError as error:
        raise ClarificationNeeded(
            f"A nyelvi modell javaslata érvénytelen ({error}). Pontosítanád a kérést?")
    # Strict until an eval set proves a looser guardrail safe: the LLM
    # may rephrase, but it may not change intent, period, focus, scope,
    # or drop an exclusion the deterministic parser found.
    if proposal.get("intent") != deterministic.get("intent"):
        raise ClarificationNeeded(
            "A nyelvi modell javaslata megváltoztatná a kérés típusát. "
            "Megerősíted az eredeti kérést?")
    if deterministic.get("period") and proposal.get("period") != deterministic["period"]:
        raise ClarificationNeeded(
            "A nyelvi modell javaslata megváltoztatná az időszakot. "
            "Megerősíted az eredeti időszakot?")
    for metric in deterministic.get("exclude_metrics", []):
        if metric in proposal.get("focus_metrics", []) or \
                metric not in proposal.get("exclude_metrics", []):
            raise ClarificationNeeded(
                f"A kérés kizárta ezt a mutatót: {metric}. Megerősíted a kizárást?")
    for site in deterministic.get("exclude_sites", []):
        if site in proposal.get("include_sites", []) or \
                site not in proposal.get("exclude_sites", []):
            raise ClarificationNeeded(
                f"A kérés kizárta ezt a telephelyet: {site}. Megerősíted a kizárást?")
    if deterministic.get("focus_metrics") and not set(
            proposal.get("focus_metrics", [])) <= set(deterministic["focus_metrics"]):
        raise ClarificationNeeded(
            "A nyelvi modell javaslata új mutatót hozna be. "
            "Megerősíted az eredeti mutatókat?")
    if deterministic.get("include_sites") and not set(
            proposal.get("include_sites", [])) <= set(deterministic["include_sites"]):
        raise ClarificationNeeded(
            "A nyelvi modell javaslata új telephelyet hozna be. "
            "Megerősíted az eredeti telephelyeket?")
    return proposal
