"""Milestone 3 (PDF Processing Engine) tests: metadata, headings,
empty/encrypted handling, persistence, page traceability."""

from __future__ import annotations

import pytest

from aip.documents import extractor, ingest
from aip.documents.extractor import PdfExtractionError
from aip.models import DocumentPage


def _pdf(lines, *, title=None, author=None, encrypted=False):
    import fitz

    doc = fitz.open()
    page = doc.new_page()
    y = 72
    for text, size in lines:
        page.insert_text((72, y), text, fontsize=size)
        y += 30
    if title or author:
        doc.set_metadata({"title": title or "", "author": author or ""})
    data = doc.tobytes()
    doc.close()
    if encrypted:
        import fitz as f2

        enc = f2.open(stream=data, filetype="pdf")
        data = enc.tobytes(encryption=f2.PDF_ENCRYPT_AES_256, user_pw="secretpw")
        enc.close()
    return data


def test_metadata_title_and_author_extracted():
    data = _pdf(
        [("Body text on the page.", 11)],
        title="Synthetic Study Title",
        author="Jane Doe",
    )
    result = extractor.extract_pdf(data)
    assert result.status == "ready"
    assert result.metadata_title == "Synthetic Study Title"
    assert result.metadata_author == "Jane Doe"


def test_missing_metadata_does_not_fail():
    data = _pdf([("Body text without any metadata at all here.", 11)])
    result = extractor.extract_pdf(data)
    assert result.status == "ready"
    assert result.metadata_title is None
    assert result.metadata_author is None


def _zero_page_pdf_bytes() -> bytes:
    """Hand-crafted minimal PDF with a /Pages count of 0.

    PyMuPDF refuses to save a zero-page document ("cannot save with
    zero pages"), so the empty-PDF fixture is built byte by byte with
    a correct xref table.
    """
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [] /Count 0 >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode()
        out += body + b"\nendobj\n"
    xref_pos = len(out)
    out += b"xref\n0 3\n"
    out += b"0000000000 65535 f \n"
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += b"trailer\n<< /Size 3 /Root 1 0 R >>\n"
    out += f"startxref\n{xref_pos}\n%%EOF".encode()
    return bytes(out)


def test_empty_pdf_classified_failed():
    result = extractor.extract_pdf(_zero_page_pdf_bytes())
    assert result.status == "failed"
    assert result.page_count == 0
    assert result.pages == []


def test_encrypted_pdf_rejected():
    data = _pdf([("Secret body text here.", 11)], encrypted=True)
    with pytest.raises(PdfExtractionError):
        extractor.extract_pdf(data)


def test_heading_title_candidate_from_large_font():
    data = _pdf([
        ("A Very Large Study Title", 24),
        ("Normal body text follows here with enough length.", 11),
        ("References", 13),
        ("Smith, J. (2020). Title. Journal, 1(1), 1-2.", 11),
    ])
    result = extractor.extract_pdf(data)
    texts = [(h.text, h.page_number, h.level) for h in result.headings]
    assert any(level == 1 and "Large Study Title" in text for text, _, level in texts)
    assert any(text.strip().lower() == "references" for text, _, _ in texts)
    assert all(page == 1 for _, page, _ in texts)


def test_heading_detection_conservative_no_false_positives():
    # Uniform body text: no size outliers, no known headings -> none.
    data = _pdf([
        ("This is plain body text number one.", 11),
        ("This is plain body text number two here.", 11),
    ])
    result = extractor.extract_pdf(data)
    assert result.headings == []


def test_page_text_accuracy_and_persistence(db_session):
    data = _pdf([
        ("First page unique marker ALPHA.", 11),
    ])
    # second page
    import fitz

    doc = fitz.open(stream=data, filetype="pdf")
    p2 = doc.new_page()
    p2.insert_text((72, 72), "Second page marker BETA.", fontsize=11)
    data = doc.tobytes()
    doc.close()

    result = ingest.ingest_upload(db_session, "multi.pdf", data)
    assert result.is_new is True
    assert result.page_count == 2
    pages = db_session.query(DocumentPage).order_by(DocumentPage.page_number).all()
    assert [p.page_number for p in pages] == [1, 2]
    assert "ALPHA" in pages[0].extracted_text
    assert "BETA" in pages[1].extracted_text
    for p in pages:
        assert p.character_count == len(p.extracted_text)


def test_ingest_exposes_metadata_and_headings(db_session):
    data = _pdf(
        [("Big Heading Text", 22), ("Body follows here now.", 11), ("References", 13)],
        title="Meta Title",
        author="Meta Author",
    )
    result = ingest.ingest_upload(db_session, "meta.pdf", data)
    assert result.title == "Meta Title"
    assert result.author == "Meta Author"
    assert result.headings  # at least the known References heading


def test_ingest_idempotent_preserves_pages(db_session, clean_pdf_bytes):
    first = ingest.ingest_upload(db_session, "clean.pdf", clean_pdf_bytes)
    second = ingest.ingest_upload(db_session, "clean.pdf", clean_pdf_bytes)
    assert second.is_new is False
    assert second.document.id == first.document.id
    assert db_session.query(DocumentPage).count() == first.page_count
