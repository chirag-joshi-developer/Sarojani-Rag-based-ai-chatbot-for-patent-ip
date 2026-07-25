"""Tests for upload text extraction."""

import fitz
import pytest

from ingestion.upload_extract import UploadExtractError, extract_upload_text


def _one_page_pdf(text: str) -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    out = doc.tobytes()
    doc.close()
    return out


def test_extract_single_page_pdf() -> None:
    data = _one_page_pdf("Section 3(k) bars certain subject matter.")
    out = extract_upload_text("sample.pdf", data)
    assert "Section 3(k)" in out


def test_reject_multi_page_pdf() -> None:
    doc = fitz.open()
    doc.new_page()
    doc.new_page()
    data = doc.tobytes()
    doc.close()
    with pytest.raises(UploadExtractError, match="single-page"):
        extract_upload_text("two.pdf", data)
