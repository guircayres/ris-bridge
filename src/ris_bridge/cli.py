"""Command-line interface for ris-bridge."""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

from . import __version__
from .formats import write_ris_file
from .models import RisRecord, SourceDatabase
from .pipeline import (
    deduplicate_records,
    export_for_zotero,
    format_prisma_markdown,
    load_and_normalize_file,
    write_duplicate_audit_csv,
    write_prisma_json,
)

_VALID_SOURCES = {db.value for db in SourceDatabase}


def parse_input_spec(spec: str) -> tuple[SourceDatabase | None, Path]:
    """Parse 'source:path' (e.g. 'lilacs:export.ris') or a plain file path (safe for Windows drive letters)."""
    if ":" in spec:
        prefix, rest = spec.split(":", 1)
        if prefix.lower() in _VALID_SOURCES and rest:
            return SourceDatabase(prefix.lower()), Path(rest)
    return None, Path(spec)


def cmd_prepare(args: argparse.Namespace) -> int:
    all_records: list[RisRecord] = []

    for spec in args.inputs:
        explicit_db, path = parse_input_spec(spec)
        if not path.exists():
            print(f"Error: input file not found: {path}", file=sys.stderr)
            return 1

        normalized, resolved_db, encoding = load_and_normalize_file(path, explicit_db=explicit_db)
        all_records.extend(normalized)
        print(f"[load] {path.name}: {len(normalized)} records (source={resolved_db.value}, encoding={encoding})")

    kept, report = deduplicate_records(all_records, skip_dedup=args.no_dedup)
    out_path = Path(args.output)
    write_ris_file(kept, out_path)

    prisma_md_path = (
        Path(args.prisma_md)
        if args.prisma_md
        else out_path.with_name(f"{out_path.stem}_prisma.md")
    )
    prisma_md_path.parent.mkdir(parents=True, exist_ok=True)
    prisma_md_path.write_text(format_prisma_markdown(report), encoding="utf-8")

    if args.prisma_json:
        write_prisma_json(report, args.prisma_json)
    if args.audit_csv:
        write_duplicate_audit_csv(report, args.audit_csv)

    print(
        f"[prisma] identified={report.total_identified}, "
        f"duplicates_removed={report.total_duplicates_removed}, "
        f"ready_for_asreview={report.total_after_dedup}"
    )
    print(f"[out] clean RIS -> {out_path}")
    print(f"[out] PRISMA 2020 report -> {prisma_md_path}")
    if args.prisma_json:
        print(f"[out] PRISMA JSON -> {args.prisma_json}")
    if args.audit_csv:
        print(f"[out] Duplicate audit CSV -> {args.audit_csv}")
    return 0


def cmd_to_zotero(args: argparse.Namespace) -> int:
    in_path = Path(args.input)
    if not in_path.exists():
        print(f"Error: input file not found: {in_path}", file=sys.stderr)
        return 1

    out_path = (
        Path(args.output)
        if args.output
        else in_path.with_name(f"{in_path.stem}_zotero.ris")
    )
    converted, stats, encoding = export_for_zotero(
        in_path,
        out_path,
        tag_prefix=args.prefix,
        keep_decision_notes=args.keep_decision_notes,
        only_relevant=args.only_relevant,
    )

    print(
        f"[to-zotero] parsed={stats.total_records} (encoding={encoding}) | "
        f"relevant={stats.relevant_count}, irrelevant={stats.irrelevant_count}, "
        f"unlabeled={stats.unlabeled_count}, preserved_notes={stats.preserved_user_notes}"
    )
    print(f"[out] Zotero-ready RIS ({len(converted)} records) -> {out_path}")
    return 0


def cmd_inspect(args: argparse.Namespace) -> int:
    in_path = Path(args.input)
    if not in_path.exists():
        print(f"Error: input file not found: {in_path}", file=sys.stderr)
        return 1

    normalized, detected_db, encoding = load_and_normalize_file(in_path)
    total = len(normalized)
    missing_ab = sum(1 for r in normalized if not r.get_first("AB"))
    missing_do = sum(1 for r in normalized if not r.get_first("DO"))
    missing_py = sum(1 for r in normalized if not r.get_first("PY"))
    langs = Counter(r.get_first("LA", default="(missing)") for r in normalized)

    print(f"File: {in_path.name}")
    print(f"Detected encoding: {encoding}")
    print(f"Detected source: {detected_db.value}")
    print(f"Total records: {total}")
    print(f"Missing abstract (AB): {missing_ab}")
    print(f"Missing DOI (DO): {missing_do}")
    print(f"Missing year (PY): {missing_py}")
    print("Languages:", ", ".join(f"{k}={v}" for k, v in langs.most_common(10)))
    return 0


def cmd_gui(_args: argparse.Namespace) -> int:
    from .gui import main as gui_main

    return gui_main()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ris-bridge",
        description=(
            "Normalize, deduplicate, and convert bibliographic exports across "
            "PubMed, Scopus, SciELO, LILACS, ASReview, and Zotero."
        ),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    p_prep = subparsers.add_parser(
        "prepare",
        help="Normalize database exports, deduplicate, and generate a PRISMA 2020 report.",
    )
    p_prep.add_argument(
        "inputs",
        nargs="+",
        help="Input .ris or PubMed .txt/.nbib files (optional source prefix, e.g. lilacs:export.ris).",
    )
    p_prep.add_argument("-o", "--output", default="asreview_ready.ris", help="Output RIS file path.")
    p_prep.add_argument("--prisma-md", default=None, help="Output path for PRISMA 2020 Markdown report.")
    p_prep.add_argument("--prisma-json", default=None, help="Output path for PRISMA 2020 JSON report.")
    p_prep.add_argument("--audit-csv", default=None, help="Output path for duplicate audit CSV.")
    p_prep.add_argument("--no-dedup", action="store_true", help="Normalize and merge without removing duplicates.")
    p_prep.set_defaults(func=cmd_prepare)

    p_zot = subparsers.add_parser(
        "to-zotero",
        help="Convert ASReview N1 decision notes into native Zotero KW tags.",
    )
    p_zot.add_argument("input", help="RIS file exported from ASReview.")
    p_zot.add_argument("-o", "--output", default=None, help="Output Zotero-ready RIS file.")
    p_zot.add_argument("--prefix", default="ASReview:", help="Tag prefix for Zotero KW tags (default: 'ASReview:').")
    p_zot.add_argument("--keep-decision-notes", action="store_true", help="Keep raw asreview_* markers in N1 notes.")
    p_zot.add_argument("--only-relevant", action="store_true", help="Export only Relevant records.")
    p_zot.set_defaults(func=cmd_to_zotero)

    p_insp = subparsers.add_parser(
        "inspect",
        help="Inspect a bibliographic file for encoding, dialect, and field completeness.",
    )
    p_insp.add_argument("input", help="File to inspect.")
    p_insp.set_defaults(func=cmd_inspect)

    p_gui = subparsers.add_parser(
        "gui",
        help="Launch the desktop graphical interface (Windows, Linux, macOS).",
    )
    p_gui.set_defaults(func=cmd_gui)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)
