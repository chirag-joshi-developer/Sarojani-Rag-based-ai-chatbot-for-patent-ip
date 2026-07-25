"""PDF loading with scanned-page detection and OCR fallback.

Strategy (per the BRD): extract native text with PyMuPDF. A page with
near-zero extractable text but image content is treated as scanned and routed
through Tesseract OCR. OCR output must pass a quality gate (mean confidence +
gibberish heuristics); pages that fail are quarantined and their text is
discarded so bad data never reaches the vector store.
"""

from __future__ import annotations

import re
import shutil

import fitz  # PyMuPDF

from config.settings import get_settings
from observability.logging import get_logger, log_extra
from ingestion.types import LoadedDocument, LoadedPage, PageSource

logger = get_logger(__name__)

_WORD_RE = re.compile(r"[A-Za-z]{2,}")


def _tesseract_available() -> bool:
    """True if the Tesseract binary is on PATH."""
    return shutil.which("tesseract") is not None


def _page_has_images(page: "fitz.Page") -> bool:
    try:
        return len(page.get_images(full=True)) > 0
    except Exception:
        return False


def _alnum_ratio(text: str) -> float:
    stripped = text.strip()
    if not stripped:
        return 0.0
    alnum = sum(1 for c in stripped if c.isalnum() or c.isspace())
    return alnum / len(stripped)


def _avg_word_len(text: str) -> float:
    words = _WORD_RE.findall(text)
    if not words:
        return 0.0
    return sum(len(w) for w in words) / len(words)


def _passes_quality_gate(text: str, mean_conf: float) -> tuple[bool, str | None]:
    """Return (ok, reason_if_failed) for an OCR page."""
    settings = get_settings()
    if not text.strip():
        return False, "ocr produced no text"
    if mean_conf < settings.ocr_min_mean_confidence:
        return False, f"low ocr confidence {mean_conf:.1f} < {settings.ocr_min_mean_confidence}"
    ratio = _alnum_ratio(text)
    if ratio < settings.ocr_min_alnum_ratio:
        return False, f"low alnum ratio {ratio:.2f} < {settings.ocr_min_alnum_ratio}"
    awl = _avg_word_len(text)
    if awl < settings.ocr_min_avg_word_len:
        return False, f"low avg word length {awl:.2f} < {settings.ocr_min_avg_word_len}"
    return True, None


def _ocr_page(page: "fitz.Page") -> tuple[str, float]:
    """Run OCR on a rasterized page. Returns (text, mean_confidence)."""
    import pytesseract  # imported lazily so the module loads without OCR installed
    from PIL import Image

    settings = get_settings()
    pix = page.get_pixmap(dpi=settings.ocr_dpi)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)

    data = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT)
    words: list[str] = []
    confidences: list[float] = []
    for word, conf in zip(data.get("text", []), data.get("conf", [])):
        if not word or not word.strip():
            continue
        try:
            conf_val = float(conf)
        except (TypeError, ValueError):
            conf_val = -1.0
        if conf_val < 0:  # -1 = no confidence reported
            continue
        words.append(word)
        confidences.append(conf_val)

    text = " ".join(words)
    mean_conf = sum(confidences) / len(confidences) if confidences else 0.0
    return text, mean_conf


def load_pdf(path: str) -> LoadedDocument:
    """Load a single PDF into a LoadedDocument, applying OCR where needed."""
    import os

    settings = get_settings()
    filename = os.path.basename(path)
    doc_result = LoadedDocument(source_filename=filename)

    ocr_ready = settings.ocr_enabled and _tesseract_available()
    if settings.ocr_enabled and not ocr_ready:
        logger.warning(
            "OCR enabled but Tesseract not found on PATH; scanned pages will be quarantined",
            extra=log_extra(source_filename=filename),
        )

    try:
        pdf = fitz.open(path)
    except Exception as exc:
        doc_result.load_error = f"failed to open pdf: {exc}"
        logger.error("failed to open pdf", extra=log_extra(source_filename=filename, error=str(exc)))
        return doc_result

    try:
        doc_result.total_pages = pdf.page_count
        for index in range(pdf.page_count):
            page = pdf[index]
            page_no = index + 1
            native_text = page.get_text("text").strip()

            if len(native_text) >= settings.scanned_page_min_chars:
                doc_result.pages.append(
                    LoadedPage(page_number=page_no, text=native_text, source=PageSource.text)
                )
                continue

            # Sparse text: blank page vs scanned page.
            if not _page_has_images(page):
                # Genuinely empty/near-empty page; keep whatever little text exists.
                doc_result.pages.append(
                    LoadedPage(
                        page_number=page_no,
                        text=native_text,
                        source=PageSource.text,
                        note="sparse page, no images",
                    )
                )
                continue

            # Scanned page.
            doc_result.is_scanned = True
            if not ocr_ready:
                doc_result.has_quarantined_pages = True
                doc_result.quarantined_pages += 1
                doc_result.pages.append(
                    LoadedPage(
                        page_number=page_no,
                        text="",
                        source=PageSource.quarantined,
                        note="scanned page and OCR unavailable",
                    )
                )
                continue

            try:
                ocr_text, mean_conf = _ocr_page(page)
            except Exception as exc:
                doc_result.has_quarantined_pages = True
                doc_result.quarantined_pages += 1
                doc_result.pages.append(
                    LoadedPage(
                        page_number=page_no,
                        text="",
                        source=PageSource.quarantined,
                        note=f"ocr error: {exc}",
                    )
                )
                logger.warning(
                    "ocr error on page",
                    extra=log_extra(source_filename=filename, page=page_no, error=str(exc)),
                )
                continue

            ok, reason = _passes_quality_gate(ocr_text, mean_conf)
            if ok:
                doc_result.ocr_pages += 1
                doc_result.pages.append(
                    LoadedPage(
                        page_number=page_no,
                        text=ocr_text,
                        source=PageSource.ocr,
                        ocr_confidence=mean_conf,
                    )
                )
                logger.info(
                    "page ocr succeeded",
                    extra=log_extra(source_filename=filename, page=page_no, confidence=round(mean_conf, 1)),
                )
            else:
                doc_result.has_quarantined_pages = True
                doc_result.quarantined_pages += 1
                doc_result.pages.append(
                    LoadedPage(
                        page_number=page_no,
                        text="",
                        source=PageSource.quarantined,
                        ocr_confidence=mean_conf,
                        note=reason,
                    )
                )
                logger.warning(
                    "page ocr quarantined",
                    extra=log_extra(source_filename=filename, page=page_no, reason=reason),
                )
    finally:
        pdf.close()

    return doc_result
