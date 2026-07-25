"""Tests for document metadata extraction."""

from datetime import date

from db.models import DocType
from ingestion.metadata import extract_metadata


def test_detects_act() -> None:
    md = extract_metadata("The Patents Act, 1970\nAn Act to amend and consolidate.", "patents.pdf")
    assert md.doc_type == DocType.act
    assert md.title


def test_detects_judgment_and_court() -> None:
    text = (
        "IN THE Delhi High Court\n"
        "Ferid Allani vs Union of India\n"
        "Judgment dated 12 December 2019\n"
        "The petitioner challenged the rejection."
    )
    md = extract_metadata(text, "allani.pdf")
    assert md.doc_type == DocType.judgment
    assert md.court is not None and "High Court" in md.court


def test_parses_date() -> None:
    md = extract_metadata("Order dated 5 January 2020 in the matter.", "x.pdf")
    assert md.document_date == date(2020, 1, 5)


def test_missing_metadata_recorded_for_judgment() -> None:
    text = "Some petitioner vs some respondent judgment with no court or citation."
    md = extract_metadata(text, "j.pdf")
    assert md.doc_type == DocType.judgment
    # court and citation unparseable -> flagged
    assert "court" in md.missing
    assert "citation" in md.missing


def test_citation_extraction() -> None:
    md = extract_metadata("Reported as AIR 2013 SC 1311 in the judgment vs matter.", "n.pdf")
    assert md.citation is not None
