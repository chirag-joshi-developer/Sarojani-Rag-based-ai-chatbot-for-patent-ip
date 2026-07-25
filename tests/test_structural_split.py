"""Tests for structure-aware pre-splitting."""

from ingestion.structural_split import split_structure


def test_splits_act_into_sections() -> None:
    text = (
        "The Patents Act, 1970\n\n"
        "1. Short title. This Act may be called the Patents Act.\n\n"
        "2. Definitions. In this Act, unless the context otherwise requires.\n\n"
        "3. What are not inventions. The following are not inventions.\n\n"
        "4. Inventions relating to atomic energy not patentable.\n"
    )
    units = split_structure(text, doc_type="act")
    refs = [u.section_reference for u in units if u.section_reference]
    assert "Section 1" in refs
    assert "Section 3" in refs
    assert len(units) >= 4


def test_section_with_subsection_label() -> None:
    text = (
        "1. First section content here for the statute body text.\n\n"
        "3(k) A mathematical method or a computer programme per se.\n\n"
        "4. Another section with enough content to register here.\n\n"
        "5. Yet another section to cross the structural threshold.\n"
    )
    units = split_structure(text, doc_type="act")
    refs = [u.section_reference for u in units if u.section_reference]
    assert any("3(k)" in r for r in refs)


def test_judgment_markers() -> None:
    text = (
        "FACTS: The appellant filed a patent application.\n\n"
        "HELD: The invention falls under Section 3(k).\n\n"
        "ORDER: The appeal is dismissed.\n"
    )
    units = split_structure(text, doc_type="judgment")
    assert len(units) >= 2


def test_unstructured_returns_single_unit() -> None:
    text = "Just a paragraph of prose with no legal structure whatsoever here."
    units = split_structure(text, doc_type="policy")
    assert len(units) == 1
    assert units[0].section_reference is None


def test_empty_text() -> None:
    assert split_structure("", doc_type="act") == []
