"""File readers and writers: encoding/mojibake repair, RIS, PubMed/MEDLINE, and PMID lists."""

from __future__ import annotations

import re
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path

from . import __version__
from .models import RisRecord, SourceDatabase

# Common UTF-8 bytes misdecoded as Latin-1/Windows-1252 (e.g., "Ã§Ã£o" -> "ção")
_MOJIBAKE_HINT_RE = re.compile(r"(?:Ã[\x80-\xbf]|Â[\x80-\xbf]|â€[™œž¦“”•–—])")
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

# RIS tag line (2-char standard tags, plus 3-char MEDLINE tags that occasionally leak into RIS)
_RIS_LINE_RE = re.compile(r"^([A-Z0-9]{2,3})\s+-\s?(.*)$")

# PubMed/MEDLINE line (2-4 uppercase chars padded before "- ")
_MEDLINE_LINE_RE = re.compile(r"^([A-Z]{2,4})\s*-\s?(.*)$")
_PMID_ONLY_LINE_RE = re.compile(r"^\d{5,10}$")

_TAG_ORDER = [
    "TY", "TI", "T1", "AU", "A1", "PY", "Y1", "DA", "JO", "T2", "JF", "J2",
    "VL", "IS", "SP", "EP", "DO", "UR", "SN", "LA", "AB", "KW", "N1", "N2",
    "AN", "DB", "ID",
]
_TAG_RANK = {tag: idx for idx, tag in enumerate(_TAG_ORDER)}


# ---------------------------------------------------------------------------
# Encoding & text cleanup
# ---------------------------------------------------------------------------

def decode_bytes(raw: bytes) -> tuple[str, str]:
    """Decode raw bytes using a prioritized encoding cascade (UTF-8-SIG, UTF-16, UTF-8, CP1252, Latin-1)."""
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig"), "utf-8-sig"
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16"), "utf-16"

    for enc in ("utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(enc), enc
        except UnicodeDecodeError:
            continue

    return raw.decode("utf-8", errors="replace"), "utf-8-replace"


def fix_mojibake(text: str) -> str:
    """Repair UTF-8-as-Latin-1/CP1252 mojibake sequences when doing so reduces corruption markers."""
    if not text or not _MOJIBAKE_HINT_RE.search(text):
        return text

    before_count = len(_MOJIBAKE_HINT_RE.findall(text))
    for source_enc in ("latin-1", "cp1252"):
        try:
            repaired = text.encode(source_enc).decode("utf-8")
            if len(_MOJIBAKE_HINT_RE.findall(repaired)) < before_count:
                return repaired
        except (UnicodeEncodeError, UnicodeDecodeError):
            continue
    return text


def clean_text(text: str) -> str:
    """Repair mojibake, strip stray control characters, and normalize Unicode to NFC."""
    if not text:
        return ""
    repaired = fix_mojibake(text)
    stripped = _CONTROL_CHARS_RE.sub("", repaired)
    return unicodedata.normalize("NFC", stripped)


def read_text_file(path: str | Path) -> tuple[str, str]:
    """Read a bibliographic file from disk, returning (cleaned_text, detected_encoding)."""
    text, encoding = decode_bytes(Path(path).read_bytes())
    return clean_text(text), encoding


# ---------------------------------------------------------------------------
# PubMed / MEDLINE (.txt / .nbib) & PMID lists
# ---------------------------------------------------------------------------

def is_pubmed_medline_text(text: str) -> bool:
    for line in text.splitlines():
        stripped = line.strip()
        if stripped:
            return bool(re.match(r"^PMID\s*-", stripped))
    return False


def is_pmid_list_text(text: str) -> bool:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    return bool(lines) and all(_PMID_ONLY_LINE_RE.match(ln) for ln in lines)


def extract_pmid_list(text: str) -> list[str]:
    seen: set[str] = set()
    pmids: list[str] = []
    for line in text.splitlines():
        token = line.strip()
        if _PMID_ONLY_LINE_RE.match(token) and token not in seen:
            seen.add(token)
            pmids.append(token)
    return pmids


def fetch_medline_by_pmids(pmids: list[str], batch_size: int = 200, timeout: int = 30) -> str:
    """Fetch PubMed/MEDLINE records from NCBI E-utilities for a list of PMIDs."""
    chunks: list[str] = []
    headers = {"User-Agent": f"ris-bridge/{__version__}"}
    for i in range(0, len(pmids), batch_size):
        batch = pmids[i : i + batch_size]
        url = (
            "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
            f"?db=pubmed&id={','.join(batch)}&rettype=medline&retmode=text&tool=ris-bridge"
        )
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                chunks.append(resp.read().decode("utf-8", errors="replace"))
        except urllib.error.URLError as exc:
            raise RuntimeError(
                f"Failed to fetch PMIDs from NCBI E-utilities ({len(batch)} IDs): {exc}"
            ) from exc
    return "\n\n".join(chunks)


def _medline_entry_to_ris(fields: dict[str, list[str]], source_file: str, index: int) -> RisRecord:
    tags: dict[str, list[str]] = {}

    if "PMID" in fields:
        tags["AN"] = [fields["PMID"][0].strip()]
    if "TI" in fields:
        tags["TI"] = [" ".join(fields["TI"])]
    if "AB" in fields:
        tags["AB"] = [" ".join(fields["AB"])]

    if "FAU" in fields:
        tags["AU"] = list(fields["FAU"])
    elif "AU" in fields:
        tags["AU"] = list(fields["AU"])

    if "DP" in fields:
        tags["DP"] = [fields["DP"][0]]
    if "JT" in fields:
        tags["JO"] = [fields["JT"][0]]
    if "TA" in fields:
        tags["J2"] = [fields["TA"][0]]
    if "VI" in fields:
        tags["VL"] = [fields["VI"][0]]
    if "IP" in fields:
        tags["IS"] = [fields["IP"][0]]
    if "PG" in fields:
        pg = fields["PG"][0].strip()
        if "-" in pg:
            sp, ep = pg.split("-", 1)
            tags["SP"] = [sp.strip()]
            if ep.strip():
                tags["EP"] = [ep.strip()]
        else:
            tags["SP"] = [pg]
    if "IS" in fields:
        tags["SN"] = list(fields["IS"])
    if "LA" in fields:
        tags["LA"] = list(fields["LA"])

    aid_vals = fields.get("AID", []) + fields.get("LID", [])
    if aid_vals:
        tags["AID"] = aid_vals

    kw_vals = fields.get("OT", []) + fields.get("MH", [])
    if kw_vals:
        tags["KW"] = kw_vals

    tags["DB"] = ["PubMed"]
    return RisRecord(
        record_type="JOUR",
        tags=tags,
        source_db=SourceDatabase.PUBMED,
        source_file=source_file,
        raw_index=index,
    )


def parse_pubmed_medline_text(text: str, source_file: str = "") -> list[RisRecord]:
    """Parse PubMed/MEDLINE (.txt/.nbib) text into RisRecord objects."""
    records: list[RisRecord] = []
    current: dict[str, list[str]] = {}
    last_tag: str | None = None

    def _flush() -> None:
        nonlocal current, last_tag
        if current:
            records.append(_medline_entry_to_ris(current, source_file, len(records)))
        current = {}
        last_tag = None

    for raw_line in text.splitlines():
        line = raw_line.rstrip("\r")
        if not line.strip():
            if current:
                _flush()
            continue

        match = _MEDLINE_LINE_RE.match(line)
        if match and not line.startswith("      "):
            tag, value = match.group(1), match.group(2).strip()
            if tag == "PMID" and current:
                _flush()
            current.setdefault(tag, []).append(value)
            last_tag = tag
        elif line.startswith("      ") and last_tag:
            stripped = line.strip()
            if stripped and current.get(last_tag):
                prev = current[last_tag][-1]
                current[last_tag][-1] = f"{prev} {stripped}" if prev else stripped

    if current:
        _flush()
    return records


# ---------------------------------------------------------------------------
# RIS parser & writer
# ---------------------------------------------------------------------------

def parse_ris_text(
    text: str,
    source_db: SourceDatabase = SourceDatabase.GENERIC,
    source_file: str = "",
) -> list[RisRecord]:
    """Parse RIS text into RisRecord objects (supports multi-line values and missing final ER)."""
    records: list[RisRecord] = []
    current_type = "JOUR"
    current_tags: dict[str, list[str]] = {}
    last_tag: str | None = None
    in_record = False

    def _flush() -> None:
        nonlocal current_type, current_tags, last_tag, in_record
        if in_record and (current_tags or current_type):
            records.append(
                RisRecord(
                    record_type=current_type or "JOUR",
                    tags=current_tags,
                    source_db=source_db,
                    source_file=source_file,
                    raw_index=len(records),
                )
            )
        current_type = "JOUR"
        current_tags = {}
        last_tag = None
        in_record = False

    for raw_line in text.splitlines():
        line = raw_line.rstrip("\r")
        match = _RIS_LINE_RE.match(line)
        if match:
            tag, value = match.group(1), match.group(2).strip()
            if tag == "TY":
                if in_record:
                    _flush()
                in_record = True
                current_type = value or "JOUR"
                last_tag = "TY"
            elif tag == "ER":
                _flush()
            else:
                if not in_record:
                    in_record = True
                current_tags.setdefault(tag, []).append(value)
                last_tag = tag
        else:
            stripped = line.strip()
            if stripped and in_record and last_tag and last_tag not in ("TY", "ER"):
                values = current_tags.get(last_tag)
                if values:
                    values[-1] = f"{values[-1]} {stripped}" if values[-1] else stripped

    if in_record:
        _flush()
    return records


def parse_bibliography_file(
    path: str | Path,
    source_db: SourceDatabase = SourceDatabase.GENERIC,
) -> tuple[list[RisRecord], str]:
    """Read and parse a .ris, PubMed/MEDLINE (.txt/.nbib), or PMID list file."""
    file_path = Path(path)
    text, encoding = read_text_file(file_path)

    if is_pubmed_medline_text(text):
        return parse_pubmed_medline_text(text, source_file=file_path.name), encoding

    if is_pmid_list_text(text):
        pmids = extract_pmid_list(text)
        medline_text = fetch_medline_by_pmids(pmids)
        return parse_pubmed_medline_text(medline_text, source_file=file_path.name), f"{encoding}+ncbi-efetch"

    return parse_ris_text(text, source_db=source_db, source_file=file_path.name), encoding


def format_ris_records(records: list[RisRecord]) -> str:
    """Serialize RisRecord objects into standard UTF-8 RIS text."""
    blocks: list[str] = []
    for rec in records:
        lines: list[str] = [f"TY  - {rec.record_type or 'JOUR'}"]
        for tag in sorted(rec.tags.keys(), key=lambda t: (_TAG_RANK.get(t, 999), t)):
            if tag in ("TY", "ER"):
                continue
            for val in rec.tags[tag]:
                cleaned = " ".join(val.splitlines()).strip()
                if cleaned:
                    lines.append(f"{tag}  - {cleaned}")
        lines.append("ER  - ")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def write_ris_file(records: list[RisRecord], path: str | Path) -> Path:
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(format_ris_records(records), encoding="utf-8")
    return out_path
