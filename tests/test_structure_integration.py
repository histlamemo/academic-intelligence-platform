"""Milestone 5 integration tests: structure analysis through ingestion
(new + idempotent paths), failed/scanned handling, backward compat."""

from __future__ import annotations

import pytest

from aip.documents import ingest
from aip.documents.structure import DocumentType, SectionKind
from aip.models import DocumentPage


def _pdf(lines_by_page, *, title=None, author=None):
    import fitz

    doc = fitz.open()
    for lines in lines_by_page:
        page = doc.new_page()
        y = 72
        for text, size in lines:
            page.insert_text((72, y), text, fontsize=size)
            y += 30
    if title or author:
        doc.set_metadata({"title": title or "", "author": author or ""})
    data = doc.tobytes()
    doc.close()
    return data


ARTICLE = [
    [("Abstract", 13), ("This study investigates examples in depth.", 11)],
    [("1. Introduction", 13), ("Background text follows here now.", 11),
     ("1.1 Background", 12), ("Subsection body text here.", 11)],
    [("2. Methodology", 13), ("We used surveys and interviews.", 11),
     ("References", 13), ("Smith, J. (2020). Title. Journal, 1(1), 1-2.", 11)],
]


def test_new_ingestion_includes_structure(db_session):
    data = _pdf(ARTICLE, title="A Study", author="Jane Doe")
    result = ingest.ingest_upload(db_session, "article.pdf", data)
    assert result.is_new is True
    assert result.structure is not None
    assert result.structure.document_type == DocumentType.JOURNAL_ARTICLE
    kinds = [s.kind for s in result.structure.sections]
    assert SectionKind.ABSTRACT in kinds
    assert SectionKind.INTRODUCTION in kinds
    assert SectionKind.REFERENCES in kinds


def test_idempotent_ingestion_also_has_structure(db_session):
    data = _pdf(ARTICLE)
    first = ingest.ingest_upload(db_session, "article.pdf", data)
    second = ingest.ingest_upload(db_session, "article.pdf", data)
    assert second.is_new is False
    assert second.document.id == first.document.id
    assert second.structure is not None
    assert second.structure.document_type == first.structure.document_type
    assert len(second.structure.sections) == len(first.structure.sections)


def test_structure_pages_traceable(db_session):
    data = _pdf(ARTICLE)
    result = ingest.ingest_upload(db_session, "article.pdf", data)
    intro = next(s for s in result.structure.sections if s.kind == SectionKind.INTRODUCTION)
    assert intro.start_page == 2
    refs = next(s for s in result.structure.sections if s.kind == SectionKind.REFERENCES)
    assert refs.start_page == 3
    assert "Surveys" not in refs.content  # methodology text not in references


def test_missing_sections_are_informational(db_session):
    data = _pdf([
        [("Abstract", 13), ("Short abstract text here.", 11),
         ("References", 13), ("Smith, J. (2020). Title. Journal, 1(1), 1-2.", 11)],
    ], title="T", author="A")
    result = ingest.ingest_upload(db_session, "short.pdf", data)
    assert result.structure is not None
    # journal-article expectations include methodology etc.; reported,
    # never raised as errors
    assert SectionKind.METHODOLOGY in result.structure.missing_expected


def test_unknown_structure_no_sections(db_session):
    data = _pdf([[("Plain prose without headings of any kind here.", 11)]])
    result = ingest.ingest_upload(db_session, "plain.pdf", data)
    assert result.structure is not None
    assert result.structure.document_type == DocumentType.UNKNOWN
    assert result.structure.sections == []


def test_scanned_pdf_has_no_structure(db_session, scanned_pdf_bytes):
    result = ingest.ingest_upload(db_session, "scan.pdf", scanned_pdf_bytes)
    assert result.status == "scanned_or_image_only"
    assert result.structure is None


def test_failed_ingestion_raises_without_structure(db_session):
    from aip.documents.extractor import PdfExtractionError

    with pytest.raises(PdfExtractionError):
        ingest.ingest_upload(db_session, "bad.pdf", b"not a pdf at all")
    assert db_session.query(DocumentPage).count() == 0


def test_backward_compat_result_defaults(db_session, clean_pdf_bytes):
    """Existing IngestResult consumers keep working; structure is additive."""
    result = ingest.ingest_upload(db_session, "clean.pdf", clean_pdf_bytes)
    assert result.document is not None
    assert result.status == "ready"
    assert result.dois
    # structure field exists and is populated for ready documents
    assert result.structure is not None
