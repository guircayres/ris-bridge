"""End-to-end CLI and GUI initialization tests for ris-bridge."""

import tkinter as tk

from ris_bridge.cli import build_parser, main, parse_input_spec
from ris_bridge.formats import parse_bibliography_file
from ris_bridge.gui import RisBridgeApp
from ris_bridge.models import SourceDatabase


def test_parse_input_spec_handles_windows_paths_and_source_prefixes():
    src, path = parse_input_spec(r"C:\Users\Research\pubmed.txt")
    assert src is None
    assert str(path).endswith("pubmed.txt")

    src2, path2 = parse_input_spec("lilacs:bvs_export.ris")
    assert src2 == SourceDatabase.LILACS
    assert str(path2) == "bvs_export.ris"


def test_cli_prepare_to_zotero_and_inspect(tmp_path):
    pubmed_file = tmp_path / "pubmed.txt"
    pubmed_file.write_text(
        "PMID- 10000001\nTI  - Paper A\nAID - 10.1000/a [doi]\nDP  - 2022\nAB  - Abstract A\n",
        encoding="utf-8",
    )
    scielo_file = tmp_path / "scielo.ris"
    scielo_file.write_bytes(
        "TY  - JOUR\nTI  - Paper A\nDO  - https://doi.org/10.1000/a\nY1  - 2022///\nER  - \n\n"
        "TY  - JOUR\nTI  - Paper B\nN2  - Resumo em português\nLA  - por\nY1  - 2023///\nER  - \n".encode("latin-1")
    )

    clean_ris = tmp_path / "asreview_ready.ris"
    prisma_md = tmp_path / "prisma.md"
    prisma_json = tmp_path / "prisma.json"
    audit_csv = tmp_path / "audit.csv"

    rc = main(
        [
            "prepare",
            str(pubmed_file),
            f"scielo:{scielo_file}",
            "-o",
            str(clean_ris),
            "--prisma-md",
            str(prisma_md),
            "--prisma-json",
            str(prisma_json),
            "--audit-csv",
            str(audit_csv),
        ]
    )
    assert rc == 0
    prepared_records, _ = parse_bibliography_file(clean_ris)
    assert len(prepared_records) == 2
    assert prisma_md.exists() and prisma_json.exists() and audit_csv.exists()

    asreview_out = tmp_path / "asreview_export.ris"
    asreview_out.write_text(
        "TY  - JOUR\nTI  - Paper A\nN1  - asreview_relevant\nER  - \n\n"
        "TY  - JOUR\nTI  - Paper B\nN1  - asreview_irrelevant\nER  - \n",
        encoding="utf-8",
    )

    zotero_out = tmp_path / "zotero_relevant.ris"
    assert main(["to-zotero", str(asreview_out), "-o", str(zotero_out), "--only-relevant"]) == 0
    zot_records, _ = parse_bibliography_file(zotero_out)
    assert len(zot_records) == 1
    assert "ASReview:Relevant" in zot_records[0].tags["KW"]

    assert main(["inspect", str(clean_ris)]) == 0


def test_gui_subcommand_and_app_creation():
    args = build_parser().parse_args(["gui"])
    assert args.command == "gui"

    try:
        root = tk.Tk()
    except tk.TclError:
        return
    try:
        app = RisBridgeApp(root)
        assert app.files_listbox is not None
    finally:
        root.destroy()
