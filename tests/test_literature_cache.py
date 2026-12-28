"""Literature cache policy tests: upsert, merge-only refresh, freshness."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from aip.literature import cache
from aip.literature.schemas import LiteratureRecord
from aip.models import LiteratureResult


def _record(**overrides) -> LiteratureRecord:
    base = dict(
        source="openalex",
        external_id="https://openalex.org/W1",
        doi_normalized="10.1000/example.2020",
        title="An Example Work",
        authors=["Jane Doe"],
        year=2020,
        venue="Journal of Examples",
        raw={"id": "W1", "version": 1},
    )
    base.update(overrides)
    return LiteratureRecord(**base)


def test_upsert_creates_then_updates_single_row(db_session):
    cache.upsert_many(db_session, [_record()])
    cache.upsert_many(db_session, [_record(raw={"id": "W1", "version": 2})])
    assert db_session.query(LiteratureResult).count() == 1
    row = db_session.query(LiteratureResult).one()
    assert row.raw_json == {"id": "W1", "version": 2}


def test_merge_only_refresh_never_erases_filled_fields(db_session):
    cache.upsert_many(db_session, [_record()])
    # Refresh with missing/empty fields must not erase stored metadata.
    cache.upsert_many(
        db_session,
        [_record(title=None, authors=[], year=None, venue=None)],
    )
    row = db_session.query(LiteratureResult).one()
    assert row.title == "An Example Work"
    assert row.authors == ["Jane Doe"]
    assert row.year == 2020
    assert row.venue == "Journal of Examples"


def test_get_by_doi_normalizes(db_session):
    cache.upsert_many(db_session, [_record()])
    found = cache.get_by_doi(db_session, "https://doi.org/10.1000/EXAMPLE.2020")
    assert found is not None
    assert cache.get_by_doi(db_session, "10.9999/nope") is None


def test_freshness_stale_after_threshold(db_session):
    row = cache.upsert_many(db_session, [_record()])[0]
    assert cache.freshness_of(row) == "fresh"
    row.fetched_at = datetime.now(timezone.utc) - timedelta(days=31)
    db_session.commit()
    assert cache.freshness_of(row) == "stale"
