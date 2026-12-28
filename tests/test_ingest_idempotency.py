"""Ingestion idempotency + persistence tests (Stage 3)."""

from __future__ import annotations

from aip.documents import ingest
from aip.models import Document, DocumentPage


def test_ingest_persists_document_and_pages(db_session, clean_pdf_bytes):
    result = ingest.ingest_upload(db_session, "clean.pdf", clean_pdf_bytes)
    assert result.is_new is True
    assert result.status == "ready"
    assert result.document.id is not None
    assert db_session.query(DocumentPage).count() == result.page_count
    # DOIs found document-wide
    assert "10.1000/clean.2020.001" in result.dois
    assert len(result.dois) == 5


def test_ingest_same_bytes_twice_is_idempotent(db_session, clean_pdf_bytes):
    first = ingest.ingest_upload(db_session, "clean.pdf", clean_pdf_bytes)
    second = ingest.ingest_upload(db_session, "clean.pdf", clean_pdf_bytes)
    assert second.is_new is False
    assert second.document.id == first.document.id
    assert db_session.query(Document).count() == 1


def test_ingest_scanned_pdf_status(db_session, scanned_pdf_bytes):
    result = ingest.ingest_upload(db_session, "scan.pdf", scanned_pdf_bytes)
    assert result.status == "scanned_or_image_only"
    row = db_session.get(Document, result.document.id)
    assert row.status == "scanned_or_image_only"
