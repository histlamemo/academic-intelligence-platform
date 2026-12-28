"""PDF extraction + scanned/corrupt detection tests (Stage 3)."""

from __future__ import annotations

import pytest

from aip.documents import extractor
from aip.documents.extractor import PdfExtractionError


def test_clean_pdf_extracts_text_and_dois(clean_pdf_bytes):
    result = extractor.extract_pdf(clean_pdf_bytes)
    assert result.status == "ready"
    assert result.page_count == 1
    assert "References" in result.pages[0].text
    assert result.total_chars == len(result.pages[0].text)
    assert result.skipped_pages == []


def test_multipage_pdf_page_numbers(clean_pdf_bytes, multipage_pdf_bytes):
    result = extractor.extract_pdf(multipage_pdf_bytes)
    assert result.page_count == 3
    assert [p.page_number for p in result.pages] == [1, 2, 3]
    assert all(p.character_count > 0 for p in result.pages)


def test_scanned_pdf_detected(scanned_pdf_bytes):
    result = extractor.extract_pdf(scanned_pdf_bytes)
    assert result.status == "scanned_or_image_only"


def test_corrupt_bytes_rejected():
    with pytest.raises(PdfExtractionError):
        extractor.extract_pdf(b"this is not a pdf at all")


def test_empty_and_non_pdf_rejected():
    with pytest.raises(PdfExtractionError):
        extractor.validate_upload(b"")
    with pytest.raises(PdfExtractionError):
        extractor.validate_upload(b"%PDF-but-not-really-a-real-pdf")


def test_page_over_limit_is_skipped_not_emptied_silently(monkeypatch):
    import fitz

    monkeypatch.setattr(extractor, "MAX_PAGE_CHARS", 10)
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "x" * 500, fontsize=11)
    data = doc.tobytes()
    doc.close()
    result = extractor.extract_pdf(data)
    assert result.skipped_pages == [1]
    assert result.pages[0].skipped is True
    assert result.pages[0].text == ""


def test_too_many_pages_rejected(monkeypatch):
    import fitz

    monkeypatch.setattr(extractor, "MAX_PAGES", 1)
    doc = fitz.open()
    for _ in range(2):
        page = doc.new_page()
        page.insert_text((72, 72), "text", fontsize=11)
    data = doc.tobytes()
    doc.close()
    with pytest.raises(PdfExtractionError):
        extractor.extract_pdf(data)
