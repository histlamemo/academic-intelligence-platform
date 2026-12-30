"""PDF ingestion service: bytes -> Document + DocumentPage rows.

Idempotent by SHA-256: uploading the same file again returns the existing
document without re-extraction. The uploaded file itself is never written
to disk and never leaves the machine.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from aip import models
from aip.documents import extractor
from aip.documents.structure import DocumentStructure, analyze_structure


@dataclass
class IngestResult:
    document: models.Document
    is_new: bool
    status: str
    page_count: int
    skipped_pages: list[int]
    dois: list[str]
    title: str | None = None
    author: str | None = None
    headings: list = field(default_factory=list)
    structure: DocumentStructure | None = None


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def ingest_upload(
    session: Session, filename: str, data: bytes
) -> IngestResult:
    """Validate, extract, and persist a PDF upload. Returns existing
    document unchanged if the same bytes were already ingested."""
    extractor.validate_upload(data)
    digest = sha256_hex(data)

    existing = session.scalar(
        select(models.Document).where(models.Document.sha256 == digest)
    )
    if existing is not None:
        from aip.doi import unique_dois

        ordered_pages = sorted(existing.pages, key=lambda p: p.page_number)
        all_text = "\n".join(p.extracted_text for p in ordered_pages)
        # Structure is compute-on-read from persisted pages (no schema
        # change); present for both new and idempotent return paths.
        structure = None
        if existing.status == "ready":
            structure = analyze_structure(ordered_pages)
        return IngestResult(
            document=existing,
            is_new=False,
            status=existing.status,
            page_count=existing.page_count,
            skipped_pages=[],
            dois=unique_dois(all_text),
            structure=structure,
        )

    extraction = extractor.extract_pdf(data)  # may raise PdfExtractionError

    document = models.Document(
        filename=filename,
        sha256=digest,
        page_count=extraction.page_count,
        status=extraction.status,
    )
    session.add(document)
    try:
        session.flush()
    except IntegrityError:
        # Concurrent identical upload: roll back and return the winner.
        session.rollback()
        existing = session.scalar(
            select(models.Document).where(models.Document.sha256 == digest)
        )
        if existing is None:
            raise
        race_structure = None
        if existing.status == "ready":
            race_structure = analyze_structure(
                sorted(existing.pages, key=lambda p: p.page_number)
            )
        return IngestResult(existing, False, existing.status,
                            existing.page_count, [], [],
                            structure=race_structure)

    for page in extraction.pages:
        session.add(
            models.DocumentPage(
                document_id=document.id,
                page_number=page.page_number,
                extracted_text=page.text,
                character_count=page.character_count,
            )
        )
    session.commit()
    session.refresh(document)

    from aip.doi import unique_dois

    all_text = "\n".join(p.text for p in extraction.pages)
    structure = None
    if extraction.status == "ready":
        structure = analyze_structure(
            extraction.pages,
            metadata_title=extraction.metadata_title,
            metadata_author=extraction.metadata_author,
        )
    return IngestResult(
        document=document,
        is_new=True,
        status=extraction.status,
        page_count=extraction.page_count,
        skipped_pages=extraction.skipped_pages,
        dois=unique_dois(all_text),
        title=extraction.metadata_title,
        author=extraction.metadata_author,
        headings=list(extraction.headings),
        structure=structure,
    )
