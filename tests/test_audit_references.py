"""Stage 4 Step 1 tests: bibliography extraction + migration + protection."""

from __future__ import annotations

from aip.audit.references import extract_and_persist, extract_references, persist_references
from aip.models import Document, DocumentPage, Reference, ReviewStatus


def _doc_with_pages(session, pages: list[tuple[int, str]], sha="b" * 64):
    doc = Document(filename="paper.pdf", sha256=sha, page_count=len(pages), status="ready")
    session.add(doc)
    session.flush()
    for number, text in pages:
        session.add(DocumentPage(document_id=doc.id, page_number=number,
                                 extracted_text=text, character_count=len(text)))
    session.commit()
    return doc


CLEAN_BIB = [
    (1, "Introduction (Smith, 2020) and (Doe, 2019).\n\nReferences\n"
        "Smith, J. (2020). A clean synthetic title. Journal of Examples, 1(1), 1-10. https://doi.org/10.1000/clean.2020.001\n"
        "Doe, A. (2019). Another clean synthetic title. Journal of Examples, 2(1), 11-20. https://doi.org/10.1000/clean.2019.002\n"),
]


def test_extracts_entries_with_fields_and_page():
    refs = extract_references(CLEAN_BIB)
    assert len(refs) == 2
    refs_sorted = sorted(refs, key=lambda r: (r.year or 0))
    doe = refs_sorted[0]
    assert doe.year == 2019
    assert doe.page_number == 1
    assert doe.doi_normalized == "10.1000/clean.2019.002"
    assert doe.authors is not None and "Doe" in doe.authors
    assert doe.has_heading is True
    assert doe.parse_confidence is not None and doe.parse_confidence > 0.5


def test_no_heading_gives_low_confidence_and_uncertain(db_session):
    doc = _doc_with_pages(db_session, [(1, "Some text (Smith, 2020).\n"
                                           "Smith, J. (2020). A title without a heading. Journal, 1.\n")])
    extracted = extract_and_persist(db_session, doc.id)
    assert extracted
    assert all(e.parse_confidence <= 0.5 for e in extracted)
    rows = db_session.query(Reference).all()
    assert rows and all(r.review_status == ReviewStatus.UNCERTAIN.value for r in rows)


def test_page_number_recorded_per_entry(db_session):
    pages = [
        (1, "Intro.\n\nReferences\nSmith, J. (2020). Title one. Journal, 1(1).\n"),
        (2, "Doe, A. (2019). Title two. Journal, 2(1). https://doi.org/10.1000/x.2019\nLee, K. (2021). Title three. Journal, 3(1).\n"),
    ]
    doc = _doc_with_pages(db_session, pages, sha="c" * 64)
    extract_and_persist(db_session, doc.id)
    rows = {r.title: r for r in db_session.query(Reference).all()}
    by_title = {t: r.page_number for t, r in rows.items() if t}
    assert by_title.get("Title one") == 1
    assert by_title.get("Title two") == 2
    assert by_title.get("Title three") == 2


def test_manual_correction_survives_re_extraction(db_session):
    doc = _doc_with_pages(db_session, CLEAN_BIB, sha="d" * 64)
    extract_and_persist(db_session, doc.id)
    row = db_session.query(Reference).filter(Reference.year == 2020).one()
    original = row.original_extracted_text
    row.raw_text = "Smith, J. (2020). USER CORRECTED TITLE. Journal, 1(1)."
    row.title = "USER CORRECTED TITLE"
    row.review_status = ReviewStatus.MANUALLY_CORRECTED.value
    db_session.commit()

    extract_and_persist(db_session, doc.id)  # must not overwrite the manual row
    refreshed = db_session.get(Reference, row.id)
    assert refreshed.title == "USER CORRECTED TITLE"
    assert refreshed.review_status == ReviewStatus.MANUALLY_CORRECTED.value
    assert refreshed.original_extracted_text == original


def test_excluded_row_never_overwritten(db_session):
    doc = _doc_with_pages(db_session, CLEAN_BIB, sha="e" * 64)
    extract_and_persist(db_session, doc.id)
    row = db_session.query(Reference).filter(Reference.year == 2019).one()
    row.review_status = ReviewStatus.EXCLUDED.value
    row.title = "EXCLUDED TITLE"
    db_session.commit()
    extract_and_persist(db_session, doc.id)
    refreshed = db_session.get(Reference, row.id)
    assert refreshed.review_status == ReviewStatus.EXCLUDED.value
    assert refreshed.title == "EXCLUDED TITLE"


def test_repeated_extraction_does_not_duplicate(db_session):
    doc = _doc_with_pages(db_session, CLEAN_BIB, sha="f" * 64)
    extract_and_persist(db_session, doc.id)
    count1 = db_session.query(Reference).count()
    extract_and_persist(db_session, doc.id)
    assert db_session.query(Reference).count() == count1


def test_migration_adds_page_number_preserving_data(tmp_path):
    """Existing DB file gains the column; rows survive (no recreate)."""
    from sqlalchemy import create_engine, inspect, text
    from sqlalchemy.orm import sessionmaker

    from aip import models

    db_path = tmp_path / "legacy.db"
    engine = create_engine(f"sqlite:///{db_path.as_posix()}", future=True)
    # Legacy schema: create references table WITHOUT page_number.
    # NOTE: REFERENCES is a reserved SQL keyword, so the table name must
    # be double-quoted in raw SQL (SQLAlchemy-generated SQL is unaffected).
    with engine.begin() as conn:
        conn.execute(text(
            'CREATE TABLE "references" (id INTEGER PRIMARY KEY, document_id INTEGER,'
            " raw_text TEXT NOT NULL, original_extracted_text TEXT NOT NULL,"
            " authors TEXT, year INTEGER, title TEXT, doi_normalized TEXT,"
            " doi_verification_status TEXT NOT NULL, doi_verification_method TEXT,"
            " doi_verification_outcome TEXT, parse_confidence FLOAT,"
            " review_status TEXT NOT NULL, reviewed_at DATETIME,"
            " literature_result_id INTEGER)"
        ))
        conn.execute(text(
            'INSERT INTO "references" (document_id, raw_text, original_extracted_text,'
            " doi_verification_status, review_status)"
            " VALUES (1, 'legacy entry', 'legacy entry', 'not_checked', 'auto_extracted')"
        ))
    engine.dispose()

    # Now run the app's init_db against the same file (additive migration).
    from aip import db as aip_db

    aip_db._engine = None
    aip_db._SessionFactory = None
    url = f"sqlite:///{db_path.as_posix()}"
    import os

    old = os.environ.get("AIP_DATABASE_URL")
    os.environ["AIP_DATABASE_URL"] = url
    try:
        aip_db.init_db()
        engine2 = aip_db.get_engine()
        cols = {c["name"] for c in inspect(engine2).get_columns("references")}
        assert "page_number" in cols
        factory = sessionmaker(bind=engine2, expire_on_commit=False)
        session = factory()
        rows = session.query(models.Reference).all()
        assert len(rows) == 1
        assert rows[0].raw_text == "legacy entry"  # data preserved
        assert rows[0].page_number is None         # nullable default
        session.close()
    finally:
        if old is None:
            os.environ.pop("AIP_DATABASE_URL", None)
        else:
            os.environ["AIP_DATABASE_URL"] = old
        aip_db._engine = None
        aip_db._SessionFactory = None
