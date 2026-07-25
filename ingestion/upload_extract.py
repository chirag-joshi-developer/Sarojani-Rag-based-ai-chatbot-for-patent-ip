"""Extract text from user-uploaded PDF or Word files (one page / short doc)."""

from __future__ import annotations

import io
from pathlib import Path

import fitz  # PyMuPDF

from config.settings import get_settings


class UploadExtractError(ValueError):
    pass


def _ext(filename: str) -> str:
    return Path(filename).suffix.lower()


def extract_pdf_first_page(data: bytes, *, max_pages: int = 1) -> str:
    doc = fitz.open(stream=data, filetype="pdf")
    try:
        if doc.page_count < 1:
            raise UploadExtractError("PDF has no pages")
        if doc.page_count > max_pages:
            raise UploadExtractError(
                f"PDF has {doc.page_count} pages; please upload a single-page document only"
            )
        return doc.load_page(0).get_text("text").strip()
    finally:
        doc.close()


def extract_docx_text(data: bytes, *, max_chars: int) -> str:
    try:
        from docx import Document
    except ImportError as exc:
        raise UploadExtractError("Word support is not installed on the server") from exc

    doc = Document(io.BytesIO(data))
    parts: list[str] = []
    total = 0
    for para in doc.paragraphs:
        t = para.text.strip()
        if not t:
            continue
        parts.append(t)
        total += len(t) + 1
        if total >= max_chars:
            break
    text = "\n".join(parts).strip()
    if not text:
        raise UploadExtractError("Could not read any text from the Word document")
    if len(text) > max_chars:
        text = text[:max_chars]
    return text


def extract_upload_text(filename: str, data: bytes) -> str:
    """Return plain text from a one-page PDF or short Word upload."""
    settings = get_settings()
    if len(data) > settings.upload_max_bytes:
        raise UploadExtractError(
            f"File too large (max {settings.upload_max_bytes // 1024} KB)"
        )

    ext = _ext(filename)
    if ext == ".pdf":
        text = extract_pdf_first_page(data, max_pages=settings.upload_max_pdf_pages)
    elif ext in (".docx",):
        text = extract_docx_text(data, max_chars=settings.upload_max_chars)
    else:
        raise UploadExtractError("Only .pdf and .docx files are supported")

    if not text:
        raise UploadExtractError(
            "No extractable text found (scanned PDFs may need OCR; try a text-based PDF or Word file)"
        )
    if len(text) > settings.upload_max_chars:
        text = text[: settings.upload_max_chars]
    return text
