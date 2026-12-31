"""Tests for encoding repair, RIS parsing/writing, PubMed MEDLINE (.txt/.nbib), and PMID lists."""

from ris_bridge.formats import (
    clean_text,
    decode_bytes,
    extract_pmid_list,
    fix_mojibake,
    format_ris_records,
    is_pmid_list_text,
    is_pubmed_medline_text,
    parse_pubmed_medline_text,
    parse_ris_text,
    read_text_file,
)


def test_decode_utf8_bom_and_latin1(tmp_path):
    bom_bytes = "\ufeffTY  - JOUR\nTI  - Atenção Primária\nER  - \n".encode("utf-8")
    text, enc = decode_bytes(bom_bytes)
    assert enc == "utf-8-sig"
    assert not text.startswith("\ufeff")
    assert "Atenção Primária" in text

    latin1_path = tmp_path / "lilacs_latin1.ris"
    latin1_path.write_bytes("TY  - JOUR\nTI  - Saúde Pública e Educação\nER  - \n".encode("latin-1"))
    read_text, detected = read_text_file(latin1_path)
    assert detected in ("cp1252", "latin-1")
    assert "Saúde Pública e Educação" in read_text


def test_fix_mojibake():
    corrupted = "AvaliaÃ§Ã£o da atenÃ§Ã£o primÃ¡ria em saÃºde"
    assert fix_mojibake(corrupted) == "Avaliação da atenção primária em saúde"
    assert clean_text("Valid ASCII & UTF-8: ação") == "Valid ASCII & UTF-8: ação"


def test_parse_ris_multiline_and_missing_final_er():
    raw = (
        "TY  - JOUR\r\n"
        "TI  - First Study\r\n"
        "AB  - Line one of abstract\r\n"
        "      line two continues here.\r\n"
        "ER  - \r\n"
        "\r\n"
        "TY  - JOUR\r\n"
        "TI  - Second Study Without ER\r\n"
        "PY - 2024\r\n"
    )
    records = parse_ris_text(raw)
    assert len(records) == 2
    assert records[0].get_first("AB") == "Line one of abstract line two continues here."
    assert records[1].get_first("PY") == "2024"

    reparsed = parse_ris_text(format_ris_records(records))
    assert len(reparsed) == 2
    assert reparsed[0].get_first("AB") == records[0].get_first("AB")


def test_pubmed_medline_and_pmid_list_detection():
    medline = """PMID- 21561655
OWN - NLM
DP  - 2011 May 21
TI  - The Brazilian health system: history, advances, and challenges.
PG  - 1778-97
LID - 10.1016/S0140-6736(11)60054-8 [doi]
AB  - Brazil is a country of continental dimensions with widespread regional and
      social inequalities.
FAU - Paim, Jairnilson
AU  - Paim J
LA  - eng
JT  - Lancet (London, England)
"""
    assert is_pubmed_medline_text(medline)
    records = parse_pubmed_medline_text(medline, source_file="pubmed.txt")
    assert len(records) == 1
    assert records[0].get_first("AN") == "21561655"
    assert records[0].get_all("AU") == ["Paim, Jairnilson"]
    assert records[0].get_first("SP") == "1778"
    assert records[0].get_first("EP") == "97"
    assert "regional and social inequalities." in records[0].get_first("AB")

    pmid_txt = "21561655\n34641849\n21561655\n"
    assert is_pmid_list_text(pmid_txt)
    assert extract_pmid_list(pmid_txt) == ["21561655", "34641849"]
