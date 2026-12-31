"""Database dialect detection and field normalization for PubMed, Scopus, SciELO, and LILACS."""

from __future__ import annotations

import re

from .formats import clean_text
from .models import RisRecord, SourceDatabase

_DOI_RE = re.compile(r"(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)", re.IGNORECASE)
_YEAR_RE = re.compile(r"\b(19\d{2}|20\d{2})\b")
_PMID_RE = re.compile(r"\b(\d{5,10})\s*\[pmid\]|\bPMID:\s*(\d{5,10})\b", re.IGNORECASE)

_LANGUAGE_MAP: dict[str, str] = {
    "en": "en", "eng": "en", "english": "en", "inglês": "en", "ingles": "en",
    "pt": "pt", "por": "pt", "portuguese": "pt", "português": "pt", "portugues": "pt",
    "es": "es", "spa": "es", "spanish": "es", "español": "es", "espanhol": "es",
    "fr": "fr", "fre": "fr", "fra": "fr", "french": "fr",
    "de": "de", "ger": "de", "deu": "de", "german": "de",
    "it": "it", "ita": "it", "italian": "it",
}


def detect_source_database(
    filename: str = "",
    records: list[RisRecord] | None = None,
) -> SourceDatabase:
    """Infer the bibliographic database dialect from filename or record metadata."""
    lower_name = filename.lower()
    if "pubmed" in lower_name or "medline" in lower_name:
        return SourceDatabase.PUBMED
    if "scopus" in lower_name:
        return SourceDatabase.SCOPUS
    if "scielo" in lower_name:
        return SourceDatabase.SCIELO
    if "lilacs" in lower_name or "bvs" in lower_name or "bireme" in lower_name:
        return SourceDatabase.LILACS

    if records:
        sample = records[:5]
        if all(r.source_db != SourceDatabase.GENERIC for r in sample):
            return sample[0].source_db
        blob = " ".join(
            " ".join(v for vals in rec.tags.values() for v in vals)
            for rec in sample
        ).lower()
        if "scopus" in blob:
            return SourceDatabase.SCOPUS
        if "scielo" in blob:
            return SourceDatabase.SCIELO
        if "lilacs" in blob or "bvsalud.org" in blob or "bireme" in blob:
            return SourceDatabase.LILACS
        if "pubmed" in blob or "[pmid]" in blob or any("AID" in rec.tags for rec in sample):
            return SourceDatabase.PUBMED

    return SourceDatabase.GENERIC


def extract_doi(raw: str) -> str:
    if not raw:
        return ""
    match = _DOI_RE.search(raw.strip())
    return match.group(1).rstrip(".,;)]}").lower() if match else ""


def extract_year(raw: str) -> str:
    if not raw:
        return ""
    match = _YEAR_RE.search(raw)
    return match.group(1) if match else ""


def normalize_language(raw: str) -> str:
    if not raw:
        return ""
    token = raw.strip().lower().rstrip(".")
    parts = [p.strip() for p in re.split(r"[;,/]", token) if p.strip()]
    seen: set[str] = set()
    unique: list[str] = []
    for p in parts:
        mapped = _LANGUAGE_MAP.get(p, p)
        if mapped not in seen:
            seen.add(mapped)
            unique.append(mapped)
    return "; ".join(unique)


def extract_pmid(rec: RisRecord) -> str:
    """Extract a PubMed ID (PMID) from AN, PM, C2 (Scopus), AID, N1, ID, or UR."""
    for tag in ("AN", "PM", "C2"):
        val = rec.get_first(tag)
        if val.isdigit() and 5 <= len(val) <= 10:
            return val
    for val in rec.get_all("AID", "N1", "ID"):
        m = _PMID_RE.search(val)
        if m:
            return m.group(1) or m.group(2)
    for ur in rec.get_all("UR"):
        m = re.search(r"pubmed\.ncbi\.nlm\.nih\.gov/(\d{5,10})", ur)
        if m:
            return m.group(1)
    return ""


def normalize_record(
    record: RisRecord,
    source_db: SourceDatabase | None = None,
) -> RisRecord:
    """Return a normalized copy of a RisRecord with standard 2-char RIS tags."""
    rec = record.clone()
    if source_db and source_db != SourceDatabase.GENERIC:
        rec.source_db = source_db
    elif rec.source_db == SourceDatabase.GENERIC:
        rec.source_db = detect_source_database(rec.source_file, [rec])

    for tag, values in list(rec.tags.items()):
        cleaned_vals = [" ".join(clean_text(v).split()) for v in values]
        cleaned_vals = [v for v in cleaned_vals if v]
        if cleaned_vals:
            rec.tags[tag] = cleaned_vals
        else:
            rec.tags.pop(tag, None)

    # 1. Title
    title = rec.get_first("TI", "T1", "CT")
    if title:
        rec.set_single("TI", title)

    # 2. Abstract (merge distinct multilingual AB blocks; fall back to N2)
    ab_blocks = rec.get_all("AB") or rec.get_all("N2")
    if ab_blocks:
        unique_abs = list(dict.fromkeys(ab_blocks))
        merged_ab = " ".join(unique_abs)
        rec.set_single("AB", merged_ab)
        if "N2" in rec.tags:
            n2_joined = " ".join(rec.tags["N2"]).strip()
            if n2_joined == merged_ab or n2_joined in merged_ab:
                rec.tags.pop("N2", None)

    # 3. Preserve PMID into AN before stripping non-standard 3-char MEDLINE AID tag
    pmid = extract_pmid(rec)
    if pmid and not rec.get_first("AN"):
        rec.set_single("AN", pmid)

    # 4. DOI
    for candidate in rec.get_all("DO", "DI", "AID", "L3", "UR"):
        doi = extract_doi(candidate)
        if doi:
            rec.set_single("DO", doi)
            break
    rec.tags.pop("DI", None)
    rec.tags.pop("AID", None)
    rec.tags.pop("DP", None)  # DP in MEDLINE is publication date; RIS uses PY/DA

    # 5. Year (check record before DP was popped via original record fallback)
    for candidate in rec.get_all("PY", "Y1", "DA") + record.get_all("DP"):
        year = extract_year(candidate)
        if year:
            rec.set_single("PY", year)
            break

    # 6. Language
    langs = rec.get_all("LA")
    if langs:
        norm_lang = normalize_language("; ".join(langs))
        if norm_lang:
            rec.set_single("LA", norm_lang)

    # 7. Authors & Journal
    if not rec.tags.get("AU") and rec.tags.get("A1"):
        rec.tags["AU"] = list(rec.tags["A1"])
    journal = rec.get_first("JO", "T2", "JF", "JA")
    if journal and not rec.tags.get("JO"):
        rec.set_single("JO", journal)

    # 8. Provenance tag
    if rec.source_db != SourceDatabase.GENERIC and not rec.tags.get("DB"):
        label = (
            rec.source_db.value.upper()
            if rec.source_db in (SourceDatabase.SCIELO, SourceDatabase.LILACS)
            else rec.source_db.value.capitalize()
        )
        rec.set_single("DB", label)

    return rec
