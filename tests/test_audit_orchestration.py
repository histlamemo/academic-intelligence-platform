"""Milestone 5 orchestration tests: result aggregation, order, lifecycle,
partial failures, cache reuse, manual preservation, empty documents."""

from __future__ import annotations

import pytest

from aip.audit import service, verify as verify_mod
from aip.literature.client import LiteratureUnavailable
from aip.literature.schemas import LiteratureRecord
from aip.models import (
    AnalysisRun,
    Citation,
    Document,
    DocumentPage,
    Finding,
    LiteratureResult,
    Reference,
    ReviewStatus,
    RiskAssessment,
)


def _record(doi="10.1000/example.2020"):
    return LiteratureRecord(
        source="crossref",
        external_id=doi,
        doi_normalized=doi,
        title="A clean synthetic title",
        authors=["Jane Doe"],
        year=2020,
        venue="Journal of Examples",
        raw={"DOI": doi},
    )


def _doc(session, pages, sha):
    doc = Document(filename="paper.pdf", sha256=sha, page_count=len(pages), status="ready")
    session.add(doc)
    session.flush()
    for number, text in pages:
        session.add(DocumentPage(document_id=doc.id, page_number=number,
                                 extracted_text=text, character_count=len(text)))
    session.commit()
    return doc


CLEAN = [
    (1, "Intro (Smith, 2020) and (Doe, 2019).\n\nReferences\n"
        "Smith, J. (2020). A clean synthetic title. Journal of Examples, 12(3), 45-60. https://doi.org/10.1000/example.2020\n"
        "Doe, A. (2019). Another clean synthetic title. Journal of Examples, 2(1), 11-20. https://doi.org/10.1000/clean.2019.002\n"
        "Lee, K. (2021). Third clean synthetic title. Journal of Examples, 3(1), 21-30. https://doi.org/10.1000/clean.2021.003\n"
        "Brown, M. (2018). Fourth clean synthetic title. Journal of Examples, 4(1), 31-40. https://doi.org/10.1000/clean.2018.004\n"
        "White, R. (2022). Fifth clean synthetic title. Journal of Examples, 5(1), 41-50. https://doi.org/10.1000/clean.2022.005\n"),
]


def _mock_ok(monkeypatch):
    monkeypatch.setattr(verify_mod.crossref, "get_by_doi", lambda doi: _record(doi))
    monkeypatch.setattr(verify_mod.openalex, "get_by_doi", lambda doi: None)


def test_result_aggregation_contains_all_components(db_session, monkeypatch):
    _mock_ok(monkeypatch)
    doc = _doc(db_session, CLEAN, sha="a" * 64)
    result = service.run_audit(db_session, doc.id)
    # lifecycle
    assert result.status == "complete"
    assert result.started_at is not None and result.finished_at is not None
    run = db_session.get(AnalysisRun, result.run_id)
    assert run.status == "complete" and run.finished_at is not None
    # component outputs
    assert len(result.references) == 5
    assert len(result.citations) >= 2
    assert result.doi_outcomes and all(
        o.status in ("verified_match", "not_checked", "checked_not_found")
        for o in result.doi_outcomes
    )
    assert result.findings and result.finding_count == len(result.findings)
    assert result.coverage_snapshot
    assert isinstance(result.warnings, list)
    assert result.assessment_id is not None


def test_component_execution_order(db_session, monkeypatch):
    """References must exist before citations match; DOI outcomes
    before APA/risk evidence finalization (checked via call order)."""
    order: list[str] = []
    _mock_ok(monkeypatch)
    orig_persist = service.ref_module.persist_references
    orig_cites = service.citations.persist_citations
    orig_verify = verify_mod.verify_reference
    orig_apa = service.apa.run_apa_audit

    def wrap(name, fn):
        def inner(*a, **k):
            order.append(name)
            return fn(*a, **k)
        return inner

    monkeypatch.setattr(service.ref_module, "persist_references", wrap("references", orig_persist))
    monkeypatch.setattr(service.citations, "persist_citations", wrap("citations", orig_cites))
    monkeypatch.setattr(verify_mod, "verify_reference", wrap("verify", orig_verify))
    monkeypatch.setattr(service.apa, "run_apa_audit", wrap("apa", orig_apa))

    doc = _doc(db_session, CLEAN, sha="b" * 64)
    service.run_audit(db_session, doc.id)
    assert order[0] == "references"
    assert order.index("citations") < order.index("verify") < order.index("apa")


def test_partial_doi_network_failure_nonfatal(db_session, monkeypatch):
    """Network failure on DOI lookup: run still completes, status is
    not_checked (distinct), warning aggregated, no crash."""

    def fake(doi):
        raise LiteratureUnavailable("network_error")

    monkeypatch.setattr(verify_mod.crossref, "get_by_doi", fake)
    monkeypatch.setattr(verify_mod.openalex, "get_by_doi", fake)
    doc = _doc(db_session, CLEAN, sha="c" * 64)
    result = service.run_audit(db_session, doc.id)
    assert result.status == "complete"
    assert result.evidence_status == "insufficient_evidence"
    assert any(o.status == "not_checked" for o in result.doi_outcomes)
    assert any("ağ" in w for w in result.warnings)


def test_fatal_component_failure_records_failed_run(db_session, monkeypatch):
    _mock_ok(monkeypatch)

    def boom(*a, **k):
        raise RuntimeError("apa exploded")

    monkeypatch.setattr(service.apa, "run_apa_audit", boom)
    doc = _doc(db_session, CLEAN, sha="d" * 64)
    with pytest.raises(RuntimeError):
        service.run_audit(db_session, doc.id)
    runs = db_session.query(AnalysisRun).all()
    assert len(runs) == 1
    assert runs[0].status == "failed"
    assert runs[0].error and "apa exploded" in runs[0].error
    assert runs[0].finished_at is not None
    # No partial findings/assessment from the failed attempt
    assert db_session.query(Finding).count() == 0
    assert db_session.query(RiskAssessment).count() == 0


def test_doi_cache_reuse_across_runs(db_session, monkeypatch):
    calls = {"n": 0}

    def counting(doi):
        calls["n"] += 1
        return _record(doi)

    monkeypatch.setattr(verify_mod.crossref, "get_by_doi", counting)
    monkeypatch.setattr(verify_mod.openalex, "get_by_doi", lambda doi: None)
    doc = _doc(db_session, CLEAN, sha="e" * 64)
    service.run_audit(db_session, doc.id)
    first_calls = calls["n"]
    assert first_calls >= 1
    assert db_session.query(LiteratureResult).count() >= 1
    service.run_audit(db_session, doc.id)
    assert calls["n"] == first_calls  # second run served from cache


def test_manual_citation_decisions_preserved(db_session, monkeypatch):
    _mock_ok(monkeypatch)
    doc = _doc(db_session, CLEAN, sha="f" * 64)
    service.run_audit(db_session, doc.id)
    cite = db_session.query(Citation).filter(Citation.cited_text.like("%Smith%")).first()
    assert cite is not None
    cite.match_status = "manually_rejected"
    db_session.commit()
    service.run_audit(db_session, doc.id)
    refreshed = db_session.get(Citation, cite.id)
    assert refreshed.match_status == "manually_rejected"


def test_empty_document_no_pages(db_session, monkeypatch):
    _mock_ok(monkeypatch)
    doc = Document(filename="empty.pdf", sha256="0" * 64, page_count=0, status="ready")
    db_session.add(doc)
    db_session.commit()
    result = service.run_audit(db_session, doc.id)
    assert result.status == "complete"
    assert result.references == []
    assert result.citations == []
    assert result.evidence_status == "insufficient_evidence"
    # Engine computes 0.0 (no findings) but the band is suppressed by the
    # evidence gate; the score must never be presented as meaningful here.
    assert result.total_score == 0.0
    assert result.band is None
    assert result.warnings


def test_transaction_consistency_after_rollback(db_session, monkeypatch):
    """After a failed run, a subsequent successful run works cleanly
    and reference/citation counts are not duplicated."""
    _mock_ok(monkeypatch)

    def boom(*a, **k):
        raise RuntimeError("boom")

    monkeypatch.setattr(service.apa, "run_apa_audit", boom)
    doc = _doc(db_session, CLEAN, sha="9" * 64)
    with pytest.raises(RuntimeError):
        service.run_audit(db_session, doc.id)
    monkeypatch.undo()
    _mock_ok(monkeypatch)
    result = service.run_audit(db_session, doc.id)
    assert result.status == "complete"
    # References were rolled back with the failed attempt, then rebuilt once
    assert db_session.query(Reference).count() == 5
    assert db_session.query(AnalysisRun).filter_by(status="complete").count() == 1
    assert db_session.query(AnalysisRun).filter_by(status="failed").count() == 1
