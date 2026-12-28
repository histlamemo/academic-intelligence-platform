"""Literature cache over the existing literature_results table.

Policy (approved, deterministic):
* Offline use: cached rows can be shown with their fetched_at stamp.
* Refresh is synchronous — show cache first, refresh inline, then show
  fresh results. No background workers.
* Merge-only refresh: a refreshed record never overwrites a non-empty
  stored field with None/empty. raw_json is replaced with the newest
  raw payload; normalized fields only fill/improve.
* Upsert key: (source, external_id). DOI identity goes through
  aip.doi.normalize_doi everywhere.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from aip import models
from aip.doi import normalize_doi
from aip.literature.schemas import LiteratureRecord
from aip.logging_config import get_logger

logger = get_logger("aip.literature.cache")

STALE_AFTER_DAYS = 30


def _freshness(fetched_at: datetime | None) -> str:
    if fetched_at is None:
        return "unknown"
    age_days = (datetime.now(timezone.utc) - fetched_at).days
    return "fresh" if age_days < STALE_AFTER_DAYS else "stale"


def _merge_into(row: models.LiteratureResult, record: LiteratureRecord) -> None:
    if record.doi_normalized and not row.doi_normalized:
        row.doi_normalized = record.doi_normalized
    if record.title:
        row.title = record.title
    if record.authors:
        row.authors = record.authors
    if record.year is not None:
        row.year = record.year
    if record.venue:
        row.venue = record.venue
    row.raw_json = record.raw
    row.fetched_at = datetime.now(timezone.utc)


def upsert_record(session: Session, record: LiteratureRecord) -> models.LiteratureResult:
    row = session.scalar(
        select(models.LiteratureResult).where(
            models.LiteratureResult.source == record.source,
            models.LiteratureResult.external_id == record.external_id,
        )
    )
    if row is None:
        row = models.LiteratureResult(
            source=record.source,
            external_id=record.external_id,
            doi_normalized=record.doi_normalized,
            title=record.title,
            authors=record.authors or None,
            year=record.year,
            venue=record.venue,
            raw_json=record.raw,
        )
        session.add(row)
    else:
        _merge_into(row, record)
    session.flush()
    return row


def upsert_many(session: Session, records: list[LiteratureRecord]) -> list[models.LiteratureResult]:
    rows = [upsert_record(session, r) for r in records]
    session.commit()
    logger.info("cache.upsert_many count=%s", len(rows))
    return rows


def get_by_source_external(
    session: Session, source: str, external_id: str
) -> models.LiteratureResult | None:
    return session.scalar(
        select(models.LiteratureResult).where(
            models.LiteratureResult.source == source,
            models.LiteratureResult.external_id == external_id,
        )
    )


def get_by_doi(session: Session, doi: str) -> models.LiteratureResult | None:
    normalized = normalize_doi(doi)
    if not normalized:
        return None
    return session.scalar(
        select(models.LiteratureResult).where(
            models.LiteratureResult.doi_normalized == normalized
        )
    )


def freshness_of(row: models.LiteratureResult) -> str:
    return _freshness(row.fetched_at)
