"""Core workflows: loading/normalizing, deduplication + PRISMA 2020 reporting, and ASReview->Zotero conversion."""

from __future__ import annotations

import csv
import json
import re
import unicodedata
from dataclasses import asdict
from pathlib import Path

from .formats import parse_bibliography_file, write_ris_file
from .models import (
    DuplicateMatch,
    PrismaReport,
    RisRecord,
    SourceDatabase,
    SourceStats,
    ZoteroConversionStats,
)
from .normalizer import detect_source_database, extract_doi, extract_pmid, extract_year, normalize_record

_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")

_DECISION_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\basreview_relevant\b", re.IGNORECASE), "Relevant"),
    (re.compile(r"\basreview_irrelevant\b", re.IGNORECASE), "Irrelevant"),
    (re.compile(r"\basreview_not_seen\b", re.IGNORECASE), "Unlabeled"),
    (re.compile(r"\basreview_prior\b", re.IGNORECASE), "Prior"),
]


# ---------------------------------------------------------------------------
# Loading & normalization helper
# ---------------------------------------------------------------------------

def load_and_normalize_file(
    path: str | Path,
    explicit_db: SourceDatabase | None = None,
) -> tuple[list[RisRecord], SourceDatabase, str]:
    """Read, auto-detect dialect, and normalize a bibliographic file.

    Returns (normalized_records, resolved_source_db, detected_encoding).
    """
    file_path = Path(path)
    raw_records, encoding = parse_bibliography_file(file_path)
    resolved_db = explicit_db or detect_source_database(file_path.name, raw_records)
    normalized = [normalize_record(r, source_db=resolved_db) for r in raw_records]
    return normalized, resolved_db, encoding


# ---------------------------------------------------------------------------
# Deduplication & PRISMA 2020 reporting
# ---------------------------------------------------------------------------

def normalize_title_for_dedup(title: str) -> str:
    if not title:
        return ""
    folded = unicodedata.normalize("NFKD", title)
    ascii_only = "".join(ch for ch in folded if not unicodedata.combining(ch))
    return _NON_ALNUM_RE.sub("", ascii_only.lower())


def _richness_score(rec: RisRecord) -> tuple[int, int, int, int]:
    ab = rec.get_first("AB", "N2")
    doi = extract_doi(rec.get_first("DO", "DI", "UR"))
    year = extract_year(rec.get_first("PY", "Y1", "DA"))
    authors = len(rec.get_all("AU", "A1"))
    return (1 if ab else 0, 1 if doi else 0, len(ab), (1 if year else 0) + min(authors, 5))


def deduplicate_records(
    records: list[RisRecord],
    prefer_richest: bool = True,
    skip_dedup: bool = False,
) -> tuple[list[RisRecord], PrismaReport]:
    """Deduplicate normalized RIS records (unless skip_dedup=True) and build a PRISMA 2020 report."""
    by_source: dict[str, SourceStats] = {}
    for rec in records:
        src = rec.source_db.value
        stats = by_source.setdefault(src, SourceStats(source_db=src))
        stats.records_identified += 1
        if rec.source_file and rec.source_file not in stats.files:
            stats.files.append(rec.source_file)

    reason_counts: dict[str, int] = {"doi": 0, "pmid": 0, "title_year": 0}
    if skip_dedup:
        for stats in by_source.values():
            stats.records_retained = stats.records_identified
        return list(records), PrismaReport(
            total_identified=len(records),
            total_duplicates_removed=0,
            total_after_dedup=len(records),
            by_source=by_source,
            duplicate_matches=[],
            dedup_breakdown_by_reason=reason_counts,
        )

    kept_records: list[RisRecord] = []
    doi_index: dict[str, int] = {}
    pmid_index: dict[str, int] = {}
    title_year_index: dict[str, int] = {}
    duplicate_matches: list[DuplicateMatch] = []

    for rec in records:
        doi = extract_doi(rec.get_first("DO", "DI", "UR"))
        pmid = extract_pmid(rec)
        norm_title = normalize_title_for_dedup(rec.get_first("TI", "T1", "CT"))
        year = extract_year(rec.get_first("PY", "Y1", "DA"))

        ty_key = ""
        if norm_title:
            if year:
                ty_key = f"{norm_title}::{year}"
            elif len(norm_title) >= 25:
                ty_key = f"{norm_title}::noyear"

        matched_idx: int | None = None
        match_reason = ""
        match_key = ""

        if doi and doi in doi_index:
            matched_idx, match_reason, match_key = doi_index[doi], "doi", doi
        elif pmid and pmid in pmid_index:
            matched_idx, match_reason, match_key = pmid_index[pmid], "pmid", pmid
        elif ty_key and ty_key in title_year_index:
            matched_idx, match_reason, match_key = title_year_index[ty_key], "title_year", ty_key

        if matched_idx is not None:
            existing = kept_records[matched_idx]
            if prefer_richest and _richness_score(rec) > _richness_score(existing):
                dropped, winner = existing, rec
                kept_records[matched_idx] = winner
                if doi and doi not in doi_index:
                    doi_index[doi] = matched_idx
                if pmid and pmid not in pmid_index:
                    pmid_index[pmid] = matched_idx
                if ty_key and ty_key not in title_year_index:
                    title_year_index[ty_key] = matched_idx
            else:
                dropped, winner = rec, existing

            reason_counts[match_reason] += 1
            by_source[dropped.source_db.value].duplicates_removed += 1
            duplicate_matches.append(
                DuplicateMatch(
                    kept_source_db=winner.source_db.value,
                    kept_source_file=winner.source_file,
                    kept_title=winner.get_first("TI", "T1", default="(no title)"),
                    dropped_source_db=dropped.source_db.value,
                    dropped_source_file=dropped.source_file,
                    dropped_title=dropped.get_first("TI", "T1", default="(no title)"),
                    match_reason=match_reason,  # type: ignore[arg-type]
                    match_key=match_key,
                )
            )
        else:
            idx = len(kept_records)
            kept_records.append(rec)
            if doi:
                doi_index[doi] = idx
            if pmid:
                pmid_index[pmid] = idx
            if ty_key:
                title_year_index[ty_key] = idx

    for stats in by_source.values():
        stats.records_retained = stats.records_identified - stats.duplicates_removed

    report = PrismaReport(
        total_identified=len(records),
        total_duplicates_removed=len(duplicate_matches),
        total_after_dedup=len(kept_records),
        by_source=by_source,
        duplicate_matches=duplicate_matches,
        dedup_breakdown_by_reason=reason_counts,
    )
    return kept_records, report


def format_prisma_markdown(report: PrismaReport) -> str:
    lines = [
        "# PRISMA 2020 - Identification & Deduplication Report",
        "",
        "## Summary (Top of PRISMA 2020 Flow Diagram)",
        "",
        f"- **Records identified from databases (n):** {report.total_identified}",
        f"- **Duplicate records removed (n):** {report.total_duplicates_removed}",
        f"- **Records screened / ready for ASReview (n):** {report.total_after_dedup}",
        "",
        "## Breakdown by Database",
        "",
        "| Database | Identified (n) | Duplicates Removed (n) | Retained (n) | Source Files |",
        "| --- | ---: | ---: | ---: | --- |",
    ]
    for src, stats in report.by_source.items():
        files_str = ", ".join(stats.files) if stats.files else "-"
        lines.append(
            f"| {src.upper()} | {stats.records_identified} | {stats.duplicates_removed} | "
            f"{stats.records_retained} | {files_str} |"
        )

    lines.extend(
        [
            "",
            "## Deduplication Method Breakdown",
            "",
            f"- **Exact DOI match:** {report.dedup_breakdown_by_reason.get('doi', 0)}",
            f"- **Exact PMID match:** {report.dedup_breakdown_by_reason.get('pmid', 0)}",
            f"- **Normalized Title + Year match:** {report.dedup_breakdown_by_reason.get('title_year', 0)}",
            "",
        ]
    )
    return "\n".join(lines)


def write_prisma_json(report: PrismaReport, path: str | Path) -> Path:
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "total_identified": report.total_identified,
        "total_duplicates_removed": report.total_duplicates_removed,
        "total_after_dedup": report.total_after_dedup,
        "dedup_breakdown_by_reason": report.dedup_breakdown_by_reason,
        "by_source": {k: asdict(v) for k, v in report.by_source.items()},
        "duplicate_matches": [asdict(m) for m in report.duplicate_matches],
    }
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return out_path


def write_duplicate_audit_csv(report: PrismaReport, path: str | Path) -> Path:
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "match_reason",
        "match_key",
        "kept_source_db",
        "kept_source_file",
        "kept_title",
        "dropped_source_db",
        "dropped_source_file",
        "dropped_title",
    ]
    with out_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for m in report.duplicate_matches:
            writer.writerow(asdict(m))
    return out_path


# ---------------------------------------------------------------------------
# ASReview -> Zotero round-trip
# ---------------------------------------------------------------------------

def convert_asreview_to_zotero(
    records: list[RisRecord],
    tag_prefix: str = "ASReview:",
    keep_decision_notes: bool = False,
) -> tuple[list[RisRecord], ZoteroConversionStats]:
    """Convert ASReview screening decisions in N1 into native Zotero KW tags."""
    stats = ZoteroConversionStats(total_records=len(records))
    converted: list[RisRecord] = []

    for record in records:
        rec = record.clone()
        remaining_notes: list[str] = []
        matched_labels: list[str] = []

        for note in rec.tags.get("N1", []):
            cleaned_note = note.strip()
            if not cleaned_note:
                continue

            found_in_note: list[str] = []
            residual = cleaned_note
            for pattern, label in _DECISION_PATTERNS:
                if pattern.search(residual):
                    found_in_note.append(label)
                    residual = pattern.sub("", residual)

            if found_in_note:
                matched_labels.extend(found_in_note)
                if keep_decision_notes:
                    remaining_notes.append(cleaned_note)
                else:
                    residual = re.sub(r"^[\s;:,|-]+|[\s;:,|-]+$", "", residual).strip()
                    if residual:
                        remaining_notes.append(residual)
            else:
                remaining_notes.append(cleaned_note)

        if remaining_notes:
            rec.tags["N1"] = remaining_notes
            stats.preserved_user_notes += len(remaining_notes)
        else:
            rec.tags.pop("N1", None)

        unique_labels = list(dict.fromkeys(matched_labels))
        for lbl in unique_labels:
            rec.add_unique("KW", f"{tag_prefix}{lbl}")

        if "Relevant" in unique_labels:
            stats.relevant_count += 1
        elif "Irrelevant" in unique_labels:
            stats.irrelevant_count += 1
        elif "Unlabeled" in unique_labels:
            stats.unlabeled_count += 1
        else:
            stats.other_records += 1

        if "Prior" in unique_labels:
            stats.prior_count += 1

        converted.append(rec)

    return converted, stats


def export_for_zotero(
    input_path: str | Path,
    output_path: str | Path,
    tag_prefix: str = "ASReview:",
    keep_decision_notes: bool = False,
    only_relevant: bool = False,
) -> tuple[list[RisRecord], ZoteroConversionStats, str]:
    """Read an ASReview RIS export, convert decisions to Zotero KW tags, and write output file."""
    records, encoding = parse_bibliography_file(input_path)
    converted, stats = convert_asreview_to_zotero(
        records,
        tag_prefix=tag_prefix,
        keep_decision_notes=keep_decision_notes,
    )
    if only_relevant:
        rel_tag = f"{tag_prefix}Relevant".lower()
        converted = [
            rec for rec in converted if any(kw.lower() == rel_tag for kw in rec.tags.get("KW", []))
        ]
    write_ris_file(converted, output_path)
    return converted, stats, encoding
