"""Tests for dialect normalization, deduplication, PRISMA 2020 reporting, and Zotero conversion."""

from ris_bridge.formats import parse_pubmed_medline_text, parse_ris_text
from ris_bridge.models import SourceDatabase
from ris_bridge.normalizer import detect_source_database, normalize_record
from ris_bridge.pipeline import (
    convert_asreview_to_zotero,
    deduplicate_records,
    format_prisma_markdown,
    write_duplicate_audit_csv,
    write_prisma_json,
)


def test_pubmed_and_lilacs_normalization_produces_clean_2char_ris_tags():
    pubmed_raw = """PMID- 36789012
TI  - Machine learning in systematic reviews
AID - 10.1016/j.jclinepi.2023.01.005 [doi]
DP  - 2023 May 12
LA  - eng
"""
    pub_norm = normalize_record(parse_pubmed_medline_text(pubmed_raw)[0])
    assert pub_norm.get_first("DO") == "10.1016/j.jclinepi.2023.01.005"
    assert pub_norm.get_first("PY") == "2023"
    assert pub_norm.get_first("LA") == "en"
    assert "AID" not in pub_norm.tags

    lilacs_raw = """TY  - JOUR
T1  - AtenÃ§Ã£o primÃ¡ria no Brasil
AB  - English abstract.
AB  - Resumo em portuguÃªs.
UR  - https://doi.org/10.1590/S0102-311X2022000100001
Y1  - 2022///
LA  - Portuguese; English
A1  - Silva, Maria
ER  - 
"""
    records = parse_ris_text(lilacs_raw)
    assert detect_source_database("lilacs_export.ris", records) == SourceDatabase.LILACS
    norm = normalize_record(records[0], source_db=SourceDatabase.LILACS)
    assert norm.get_first("TI") == "Atenção primária no Brasil"
    assert norm.get_first("AB") == "English abstract. Resumo em português."
    assert norm.get_first("DO") == "10.1590/s0102-311x2022000100001"
    assert norm.get_first("PY") == "2022"
    assert norm.get_first("LA") == "pt; en"
    assert norm.get_all("AU") == ["Silva, Maria"]


def test_dedup_across_doi_scopus_c2_pmid_and_title_year(tmp_path):
    records = [
        # 1 & 2 match by DOI; Scopus has abstract so it wins
        normalize_record(
            parse_pubmed_medline_text("PMID- 11111111\nTI  - Study One\nAID - 10.1000/test.1 [doi]\nDP  - 2023\n", "pubmed.txt")[0]
        ),
        normalize_record(
            parse_ris_text("TY  - JOUR\nTI  - Study One\nAB  - Full Scopus abstract.\nDO  - https://doi.org/10.1000/TEST.1\nPY  - 2023\nER  - \n", SourceDatabase.SCOPUS, "scopus.ris")[0]
        ),
        # 3 & 4 match by PMID (PubMed PMID vs Scopus C2)
        normalize_record(
            parse_pubmed_medline_text("PMID- 34641849\nTI  - Spatial analysis of TB\nDP  - 2021\n", "pubmed.txt")[0]
        ),
        normalize_record(
            parse_ris_text("TY  - JOUR\nTI  - Spatial analysis of tuberculosis cure\nC2  - 34641849\nPY  - 2021\nAB  - TB abstract.\nER  - \n", SourceDatabase.SCOPUS, "scopus.ris")[0]
        ),
        # 5 & 6 match by normalized title + year
        normalize_record(
            parse_ris_text("TY  - JOUR\nTI  - Revisão sistemática em saúde pública\nPY  - 2021\nAB  - Resumo SciELO.\nER  - \n", SourceDatabase.SCIELO, "scielo.ris")[0]
        ),
        normalize_record(
            parse_ris_text("TY  - JOUR\nTI  - Revisao sistematica em saude publica!\nPY  - 2021\nER  - \n", SourceDatabase.LILACS, "lilacs.ris")[0]
        ),
    ]

    kept, report = deduplicate_records(records)
    assert report.total_identified == 6
    assert report.total_duplicates_removed == 3
    assert report.total_after_dedup == 3
    assert report.dedup_breakdown_by_reason == {"doi": 1, "pmid": 1, "title_year": 1}
    assert any("Full Scopus abstract." in r.get_first("AB") for r in kept)

    md = format_prisma_markdown(report)
    assert "Records identified from databases (n):** 6" in md
    assert "Duplicate records removed (n):** 3" in md
    assert write_prisma_json(report, tmp_path / "prisma.json").exists()
    assert write_duplicate_audit_csv(report, tmp_path / "audit.csv").exists()


def test_asreview_n1_to_zotero_kw_preserves_user_notes():
    raw = """TY  - JOUR
TI  - Included Study
N1  - asreview_relevant
N1  - Check sample size in full text
KW  - Machine Learning
ER  - 

TY  - JOUR
TI  - Excluded Study
N1  - asreview_irrelevant
ER  - 

TY  - JOUR
TI  - Unseen Study
N1  - asreview_not_seen
ER  - 
"""
    converted, stats = convert_asreview_to_zotero(parse_ris_text(raw))
    assert (stats.total_records, stats.relevant_count, stats.irrelevant_count, stats.unlabeled_count) == (3, 1, 1, 1)
    assert stats.preserved_user_notes == 1
    assert "ASReview:Relevant" in converted[0].tags["KW"]
    assert "Machine Learning" in converted[0].tags["KW"]
    assert converted[0].tags["N1"] == ["Check sample size in full text"]
    assert "N1" not in converted[1].tags
