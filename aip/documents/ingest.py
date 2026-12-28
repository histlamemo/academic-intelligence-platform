"""PDF ingestion service: bytes -> Document + DocumentPage rows.

Idempotent by SHA-256: uploading the same file again returns the existing
document without re-extraction. The uploaded file itself is never written
to disk and never leaves the machine.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from aip import models
from aip.documents import extractor


@dataclass
class IngestResult:
    document: models.Document
    is_new: bool
    status: str
    page_count: int
    skipped_pages: list[int]
    dois: list[str]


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

        all_text = "\n".join(
            p.extracted_text
            for p in sorted(existing.pages, key=lambda p: p.page_number)
        )
        return IngestResult(
            document=existing,
            is_new=False,
            status=existing.status,
            page_count=existing.page_count,
            skipped_pages=[],
            dois=unique_dois(all_text),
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
        return IngestResult(existing, False, existing.status,
                            existing.page_count, [], [])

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
    return IngestResult(
        document=document,
        is_new=True,
        status=extraction.status,
        page_count=extraction.page_count,
        skipped_pages=extraction.skipped_pages,
        dois=unique_dois(all_text),
    )
