"""Stage 4 Step 5 tests: audit orchestration service (mocked DOI clients)."""

from __future__ import annotations

import pytest

from aip.audit import service, verify as verify_mod
from aip.config import SCORING_CONFIG
from aip.literature.client import LiteratureUnavailable
from aip.literature.schemas import LiteratureRecord
from aip.models import (
    AnalysisRun,
    Citation,
    Document,
    DocumentPage,
    Finding,
    Reference,
    ReviewStatus,
    RiskAssessment,
)


def _record(doi="10.1000/example.2020", title="A clean synthetic title",
            authors=("Jane Doe",), year=2020):
    return LiteratureRecord(
        source="crossref",
        external_id=doi,
        doi_normalized=doi,
        title=title,
        authors=list(authors),
        year=year,
        venue="Journal of Examples",
        raw={"DOI": doi},
    )


def _doc(session, pages, sha="1" * 64, filename="paper.pdf"):
    doc = Document(filename=filename, sha256=sha, page_count=len(pages), status="ready")
    session.add(doc)
    session.flush()
    for number, text in pages:
        session.add(DocumentPage(document_id=doc.id, page_number=number,
                                 extracted_text=text, character_count=len(text)))
    session.commit()
    return doc


CLEAN_PAGES = [
    (1, "Intro (Smith, 2020) and (Doe, 2019).\n\nReferences\n"
        "Smith, J. (2020). A clean synthetic title. Journal of Examples, 12(3), 45-60. https://doi.org/10.1000/example.2020\n"
        "Doe, A. (2019). Another clean synthetic title. Journal of Examples, 2(1), 11-20. https://doi.org/10.1000/clean.2019.002\n"
        "Lee, K. (2021). Third clean synthetic title. Journal of Examples, 3(1), 21-30. https://doi.org/10.1000/clean.2021.003\n"
        "Brown, M. (2018). Fourth clean synthetic title. Journal of Examples, 4(1), 31-40. https://doi.org/10.1000/clean.2018.004\n"
        "White, R. (2022). Fifth clean synthetic title. Journal of Examples, 5(1), 41-50. https://doi.org/10.1000/clean.2022.005\n"),
]


def _mock_crossref(monkeypatch, record=None, exc=None):
    def fake_get(doi):
        if exc:
            raise exc
        return record

    monkeypatch.setattr(verify_mod.crossref, "get_by_doi", fake_get)
    monkeypatch.setattr(verify_mod.openalex, "get_by_doi", lambda doi: None)


def test_end_to_end_audit(db_session, monkeypatch):
    _mock_crossref(monkeypatch, record=_record())
    doc = _doc(db_session, CLEAN_PAGES)
    result = service.run_audit(db_session, doc.id)
    assert result.run_id is not None
    assert result.assessment_id is not None
    assert result.total_score is not None
    assert db_session.query(Reference).count() == 5
    assert db_session.query(Citation).count() >= 2
    assert db_session.query(Finding).filter_by(analysis_run_id=result.run_id).count() >= 1
    run = db_session.get(AnalysisRun, result.run_id)
    assert run.status == "complete"


def test_second_run_no_duplicate_records(db_session, monkeypatch):
    _mock_crossref(monkeypatch, record=_record())
    doc = _doc(db_session, CLEAN_PAGES, sha="2" * 64)
    service.run_audit(db_session, doc.id)
    refs1 = db_session.query(Reference).count()
    cites1 = db_session.query(Citation).count()
    runs1 = db_session.query(AnalysisRun).count()
    findings1 = db_session.query(Finding).count()

    second = service.run_audit(db_session, doc.id)
    assert db_session.query(Reference).count() == refs1
    assert db_session.query(Citation).count() == cites1
    assert db_session.query(AnalysisRun).count() == runs1 + 1
    # Findings are per-run: second run adds its own set
    assert db_session.query(Finding).count() > findings1
    assert db_session.query(Finding).filter_by(analysis_run_id=second.run_id).count() >= 1
    assert db_session.query(RiskAssessment).count() == 2


def test_manual_corrections_survive_service_run(db_session, monkeypatch):
    _mock_crossref(monkeypatch, record=_record())
    doc = _doc(db_session, CLEAN_PAGES, sha="3" * 64)
    service.run_audit(db_session, doc.id)
    row = db_session.query(Reference).filter(Reference.year == 2020).one()
    original = row.original_extracted_text
    row.title = "USER CORRECTED TITLE"
    row.review_status = ReviewStatus.MANUALLY_CORRECTED.value
    db_session.commit()

    service.run_audit(db_session, doc.id)
    refreshed = db_session.get(Reference, row.id)
    assert refreshed.title == "USER CORRECTED TITLE"
    assert refreshed.review_status == ReviewStatus.MANUALLY_CORRECTED.value
    assert refreshed.original_extracted_text == original


def test_doi_network_failure_distinct(db_session, monkeypatch):
    _mock_crossref(monkeypatch, exc=LiteratureUnavailable("network_error"))
    doc = _doc(db_session, CLEAN_PAGES, sha="4" * 64)
    result = service.run_audit(db_session, doc.id)
    # network: checked=0 for DOI categories -> insufficient evidence, no crash
    assert result.total_score is not None  # still computed (stored)
    assert result.evidence_status == "insufficient_evidence"
    assert result.band is None
    refs = db_session.query(Reference).all()
    assert all(
        r.doi_verification_status == "not_checked" for r in refs if r.doi_normalized
    )


def test_apa_findings_persisted(db_session, monkeypatch):
    _mock_crossref(monkeypatch, record=_record())
    pages = [
        (1, "Intro (Doe, 2020).\n\nReferences\n"
            "Doe, J. 2020. A clean synthetic title. Journal of Examples, 12(3), 45-60. 10.1000/example.2020\n"
            "Smith, J. (2020). A clean synthetic title. Journal of Examples, 12(3), 45-60. https://doi.org/10.1000/example.2020\n"
            "Lee, K. (2021). Third title here now. Journal of Examples, 3(1), 21-30. https://doi.org/10.1000/clean.2021.003\n"
            "Brown, M. (2018). Fourth title here now. Journal of Examples, 4(1), 31-40. https://doi.org/10.1000/clean.2018.004\n"
            "White, R. (2022). Fifth title here now. Journal of Examples, 5(1), 41-50. https://doi.org/10.1000/clean.2022.005\n"),
    ]
    doc = _doc(db_session, pages, sha="5" * 64)
    result = service.run_audit(db_session, doc.id)
    apa_rows = db_session.query(Finding).filter(
        Finding.category.in_(list(SCORING_CONFIG["weights"]))
    ).all()
    assert apa_rows
    assert any(r.category == "apa_reference_format" for r in apa_rows)
    assert all(r.analysis_run_id == result.run_id for r in apa_rows)
    # evidence preserved on findings
    assert all(r.evidence_text for r in apa_rows if r.category == "apa_reference_format")


def test_risk_assessment_integration(db_session, monkeypatch):
    _mock_crossref(monkeypatch, record=_record())
    doc = _doc(db_session, CLEAN_PAGES, sha="6" * 64)
    result = service.run_audit(db_session, doc.id)
    assessment = db_session.get(RiskAssessment, result.assessment_id)
    assert assessment is not None
    assert assessment.formula_version == SCORING_CONFIG["formula_version"]
    assert assessment.weights_snapshot == SCORING_CONFIG["weights"]
    assert 0 <= assessment.total_score <= 100
    assert assessment.factors  # factor rows persisted


def test_transaction_rollback_on_failure(db_session, monkeypatch):
    doc = _doc(db_session, CLEAN_PAGES, sha="7" * 64)

    def boom(*args, **kwargs):
        raise RuntimeError("simulated failure")

    _mock_crossref(monkeypatch, record=_record())
    monkeypatch.setattr(service.apa, "run_apa_audit", boom)
    with pytest.raises(RuntimeError):
        service.run_audit(db_session, doc.id)
    # Milestone 5 contract: partial work rolls back, but the failure
    # itself is recorded as a failed run (never left 'running').
    runs = db_session.query(AnalysisRun).all()
    assert len(runs) == 1
    assert runs[0].status == "failed"
    assert runs[0].finished_at is not None
    assert db_session.query(Finding).count() == 0
    assert db_session.query(RiskAssessment).count() == 0


def test_missing_bibliography_heading_low_confidence(db_session, monkeypatch):
    _mock_crossref(monkeypatch, record=_record())
    pages = [(1, "Body (Smith, 2020).\nSmith, J. (2020). A title without heading. Journal, 1(1), 1-2.\n")]
    doc = _doc(db_session, pages, sha="8" * 64)
    service.run_audit(db_session, doc.id)
    refs = db_session.query(Reference).all()
    assert refs
    assert all(r.parse_confidence is not None and r.parse_confidence <= 0.5 for r in refs)


def test_low_confidence_no_spurious_apa_violations(db_session, monkeypatch):
    _mock_crossref(monkeypatch, record=_record())
    pages = [(1, "Body (Smith, 2020).\nSmith, J. (2020). A title without heading. Journal, 1(1), 1-2.\n")]
    doc = _doc(db_session, pages, sha="9" * 64)
    result = service.run_audit(db_session, doc.id)
    apa_rows = db_session.query(Finding).filter_by(category="apa_reference_format").all()
    # low confidence -> APA reference checks skipped; coverage reported instead
    assert apa_rows == []
    assert result.skipped_coverage
