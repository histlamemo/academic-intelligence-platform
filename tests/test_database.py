"""Database model / integrity tests."""

from __future__ import annotations

import pytest
from sqlalchemy.exc import IntegrityError

from aip.models import (
    AnalysisRun,
    Citation,
    Document,
    DocumentLiteratureLink,
    DocumentPage,
    Finding,
    LiteratureResult,
    Reference,
    ReviewStatus,
)


def _doc(session, sha="a" * 64):
    d = Document(filename="paper.pdf", sha256=sha, page_count=1, status="ready")
    session.add(d)
    session.flush()
    return d


def test_document_sha_unique(db_session):
    _doc(db_session)
    db_session.add(Document(filename="copy.pdf", sha256="a" * 64, page_count=1))
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_page_unique_per_document(db_session):
    d = _doc(db_session)
    db_session.add(DocumentPage(document_id=d.id, page_number=1, extracted_text="x"))
    db_session.flush()
    db_session.add(DocumentPage(document_id=d.id, page_number=1, extracted_text="y"))
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_foreign_key_enforced(db_session):
    db_session.add(Reference(
        document_id=99999,
        raw_text="orphan",
        original_extracted_text="orphan",
    ))
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_literature_cache_survives_document_delete(db_session):
    d = _doc(db_session)
    lit = LiteratureResult(source="crossref", external_id="10.1000/xyz",
                           doi_normalized="10.1000/xyz", title="T")
    db_session.add(lit)
    db_session.flush()
    db_session.add(DocumentLiteratureLink(
        document_id=d.id, literature_result_id=lit.id,
        relation_type="saved_from_search",
    ))
    db_session.commit()

    db_session.delete(d)
    db_session.commit()
    assert db_session.query(LiteratureResult).count() == 1
    assert db_session.query(DocumentLiteratureLink).count() == 0


def test_runs_are_append_only_rows(db_session):
    d = _doc(db_session)
    r1 = AnalysisRun(document_id=d.id, run_type="full_audit", status="complete")
    db_session.add(r1)
    db_session.flush()
    r2 = AnalysisRun(document_id=d.id, run_type="full_audit", status="complete")
    db_session.add(r2)
    db_session.flush()
    assert db_session.query(AnalysisRun).filter_by(document_id=d.id).count() == 2


def test_reference_original_text_preserved_on_review(db_session):
    d = _doc(db_session)
    ref = Reference(
        document_id=d.id,
        raw_text="corrected text",
        original_extracted_text="raw extracted text",
        doi_verification_status="checked_not_found",
    )
    db_session.add(ref)
    db_session.flush()
    ref.review_status = ReviewStatus.MANUALLY_CORRECTED.value
    db_session.commit()
    db_session.refresh(ref)
    assert ref.original_extracted_text == "raw extracted text"
    assert ref.raw_text == "corrected text"


def test_citation_allows_repeated_citations(db_session):
    d = _doc(db_session)
    ref = Reference(document_id=d.id, raw_text="r",
                    original_extracted_text="r")
    db_session.add(ref)
    db_session.flush()
    for _ in range(3):
        db_session.add(Citation(document_id=d.id, reference_id=ref.id,
                                cited_text="(Smith, 2020)", page_number=1))
    db_session.flush()
    assert db_session.query(Citation).count() == 3


def test_finding_stores_evidence_snapshot(db_session):
    d = _doc(db_session)
    run = AnalysisRun(document_id=d.id, run_type="full_audit", status="complete")
    db_session.add(run)
    db_session.flush()
    db_session.add(Finding(
        document_id=d.id, analysis_run_id=run.id, module="audit",
        category="unmatched_citation", severity="medium",
        unit_type="citation", unit_key="cite:1",
        evidence_text="(Ghost, 1999) on page 3", page_number=3,
        explanation="Cited work not in reference list.",
    ))
    db_session.commit()
    f = db_session.query(Finding).one()
    assert f.evidence_text == "(Ghost, 1999) on page 3"
    assert f.page_number == 3
