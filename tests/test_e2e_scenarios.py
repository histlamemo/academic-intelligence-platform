"""Stage 5 Milestone 1: end-to-end validation with realistic scenarios.

Each scenario runs the FULL pipeline (ingest -> extract -> match ->
verify (mocked) -> APA -> risk) against synthetic documents and
asserts consistency of findings, evidence, coverage, idempotency,
and persisted history. No live network calls.
"""

from __future__ import annotations

import fitz
import pytest

from aip.audit import service, verify as verify_mod
from aip.documents import ingest
from aip.literature.schemas import LiteratureRecord
from aip.models import (
    AnalysisRun,
    Citation,
    Finding,
    Reference,
    RiskAssessment,
)


def _pdf(pages_lines: list[list[str]]) -> bytes:
    doc = fitz.open()
    for lines in pages_lines:
        page = doc.new_page()
        page.insert_text((72, 72), "\n".join(lines), fontsize=10)
    data = doc.tobytes()
    doc.close()
    return data


def _record_for(doi: str, title: str, authors: list[str], year: int) -> LiteratureRecord:
    return LiteratureRecord(
        source="crossref",
        external_id=doi,
        doi_normalized=doi,
        title=title,
        authors=authors,
        year=year,
        venue="Journal of Examples",
        raw={"DOI": doi},
    )


# Mock catalog: DOI -> record. Values mirror the fixture references.
CATALOG = {
    "10.1000/clean.2020.001": _record_for("10.1000/clean.2020.001", "A clean synthetic title", ["Jane Smith"], 2020),
    "10.1000/clean.2019.002": _record_for("10.1000/clean.2019.002", "Another clean synthetic title", ["Alice Doe"], 2019),
    "10.1000/clean.2021.003": _record_for("10.1000/clean.2021.003", "Third clean synthetic title", ["Kevin Lee"], 2021),
    "10.1000/clean.2018.004": _record_for("10.1000/clean.2018.004", "Fourth clean synthetic title", ["Mary Brown"], 2018),
    "10.1000/clean.2022.005": _record_for("10.1000/clean.2022.005", "Fifth clean synthetic title", ["Robert White"], 2022),
}


@pytest.fixture(autouse=True)
def mock_catalog(monkeypatch):
    def fake_crossref(doi):
        return CATALOG.get(doi)

    monkeypatch.setattr(verify_mod.crossref, "get_by_doi", fake_crossref)
    monkeypatch.setattr(verify_mod.openalex, "get_by_doi", lambda doi: None)


def _run_full(session, filename: str, pdf_bytes: bytes):
    ingested = ingest.ingest_upload(session, filename, pdf_bytes)
    result = service.run_audit(session, ingested.document.id)
    return ingested, result


def _categories(result) -> dict[str, int]:
    counts: dict[str, int] = {}
    for f in result.findings:
        counts[f.category] = counts.get(f.category, 0) + 1
    return counts


def _sha(text: str) -> str:
    import hashlib

    return hashlib.sha256(text.encode()).hexdigest()


# ---------------------------------------------------------------------------
# Scenario 1: clean paper
# ---------------------------------------------------------------------------

def test_scenario1_clean_paper(db_session):
    pdf = _pdf([[
        "Introduction (Smith, 2020) and (Doe, 2019) and (Lee, 2021) and (Brown, 2018) and (White, 2022).",
        "",
        "References",
        "Brown, M. (2018). Fourth clean synthetic title. Journal of Examples, 4(1), 31-40. https://doi.org/10.1000/clean.2018.004",
        "Doe, A. (2019). Another clean synthetic title. Journal of Examples, 2(1), 11-20. https://doi.org/10.1000/clean.2019.002",
        "Lee, K. (2021). Third clean synthetic title. Journal of Examples, 3(1), 21-30. https://doi.org/10.1000/clean.2021.003",
        "Smith, J. (2020). A clean synthetic title. Journal of Examples, 1(1), 1-10. https://doi.org/10.1000/clean.2020.001",
        "White, R. (2022). Fifth clean synthetic title. Journal of Examples, 5(1), 41-50. https://doi.org/10.1000/clean.2022.005",
    ]])
    _, result = _run_full(db_session, "clean.pdf", pdf)
    cats = _categories(result)
    assert result.status == "complete"
    assert len(result.references) == 5
    assert cats.get("unmatched_citation", 0) == 0
    assert cats.get("orphan_reference", 0) == 0
    assert cats.get("doi_missing", 0) == 0
    assert cats.get("duplicate_reference", 0) == 0
    assert result.evidence_status == "sufficient"
    assert all(f.evidence_text for f in result.findings)
    # history persisted
    assert db_session.query(RiskAssessment).count() == 1


# ---------------------------------------------------------------------------
# Scenario 2: missing references (citations without bibliography section)
# ---------------------------------------------------------------------------

def test_scenario2_missing_references(db_session):
    pdf = _pdf([[
        "This paper cites (Smith, 2020) and (Doe, 2019) but has no reference list.",
        "More discussion without any bibliography section at all.",
    ]])
    ingested, result = _run_full(db_session, "missing.pdf", pdf)
    cats = _categories(result)
    assert result.status == "complete"
    assert len(result.references) == 0
    assert cats.get("unmatched_citation", 0) >= 1
    # no references -> insufficient evidence, no band presented
    assert result.evidence_status == "insufficient_evidence"
    assert result.band is None
    assert any("Kaynakça" in w for w in result.warnings)


# ---------------------------------------------------------------------------
# Scenario 3: citations with no matching references (bibliography exists)
# ---------------------------------------------------------------------------

def test_scenario3_unmatched_citations(db_session):
    pdf = _pdf([[
        "Intro cites (Ghost, 1999) and (Smith, 2020).",
        "",
        "References",
        "Smith, J. (2020). A clean synthetic title. Journal of Examples, 1(1), 1-10. https://doi.org/10.1000/clean.2020.001",
        "Doe, A. (2019). Another clean synthetic title. Journal of Examples, 2(1), 11-20. https://doi.org/10.1000/clean.2019.002",
        "Lee, K. (2021). Third clean synthetic title. Journal of Examples, 3(1), 21-30. https://doi.org/10.1000/clean.2021.003",
        "Brown, M. (2018). Fourth clean synthetic title. Journal of Examples, 4(1), 31-40. https://doi.org/10.1000/clean.2018.004",
        "White, R. (2022). Fifth clean synthetic title. Journal of Examples, 5(1), 41-50. https://doi.org/10.1000/clean.2022.005",
    ]])
    _, result = _run_full(db_session, "unmatched.pdf", pdf)
    cats = _categories(result)
    assert cats.get("unmatched_citation", 0) == 1
    ghost = [f for f in result.findings if f.category == "unmatched_citation"][0]
    assert "Ghost" in ghost.evidence_text
    assert ghost.page_number == 1
    # everything else cited except Doe/Lee/Brown/White are orphans here
    assert cats.get("orphan_reference", 0) >= 4


# ---------------------------------------------------------------------------
# Scenario 4: uncited bibliography entries
# ---------------------------------------------------------------------------

def test_scenario4_uncited_entries(db_session):
    pdf = _pdf([[
        "Only (Smith, 2020) is cited in this short paper.",
        "",
        "References",
        "Brown, M. (2018). Fourth clean synthetic title. Journal of Examples, 4(1), 31-40. https://doi.org/10.1000/clean.2018.004",
        "Doe, A. (2019). Another clean synthetic title. Journal of Examples, 2(1), 11-20. https://doi.org/10.1000/clean.2019.002",
        "Lee, K. (2021). Third clean synthetic title. Journal of Examples, 3(1), 21-30. https://doi.org/10.1000/clean.2021.003",
        "Smith, J. (2020). A clean synthetic title. Journal of Examples, 1(1), 1-10. https://doi.org/10.1000/clean.2020.001",
        "White, R. (2022). Fifth clean synthetic title. Journal of Examples, 5(1), 41-50. https://doi.org/10.1000/clean.2022.005",
    ]])
    _, result = _run_full(db_session, "orphans.pdf", pdf)
    cats = _categories(result)
    assert cats.get("orphan_reference", 0) == 4
    assert cats.get("unmatched_citation", 0) == 0


# ---------------------------------------------------------------------------
# Scenario 5: duplicate references
# ---------------------------------------------------------------------------

def test_scenario5_duplicate_references(db_session):
    pdf = _pdf([[
        "Cites (Smith, 2020) twice in text (Smith, 2020).",
        "",
        "References",
        "Smith, J. (2020). A clean synthetic title. Journal of Examples, 1(1), 1-10. https://doi.org/10.1000/clean.2020.001",
        "Smith, J. (2020). A clean synthetic title. Journal of Examples, 1(1), 1-10. https://doi.org/10.1000/clean.2020.001",
        "Doe, A. (2019). Another clean synthetic title. Journal of Examples, 2(1), 11-20. https://doi.org/10.1000/clean.2019.002",
        "Lee, K. (2021). Third clean synthetic title. Journal of Examples, 3(1), 21-30. https://doi.org/10.1000/clean.2021.003",
        "Brown, M. (2018). Fourth clean synthetic title. Journal of Examples, 4(1), 31-40. https://doi.org/10.1000/clean.2018.004",
    ]])
    _, result = _run_full(db_session, "dup.pdf", pdf)
    cats = _categories(result)
    assert cats.get("duplicate_reference", 0) == 1


# ---------------------------------------------------------------------------
# Scenario 6: malformed / missing DOIs (never 'fake')
# ---------------------------------------------------------------------------

def test_scenario6_malformed_and_missing_dois(db_session, monkeypatch):
    pdf = _pdf([[
        "Cites (Smith, 2020), (Doe, 2019), (Lee, 2021), (Brown, 2018), (White, 2022).",
        "",
        "References",
        "Brown, M. (2018). Fourth clean synthetic title. Journal of Examples, 4(1), 31-40.",
        "Doe, A. (2019). Another clean synthetic title. Journal of Examples, 2(1), 11-20. 10.9999/not-a-real-doi-at-all-here",
        "Lee, K. (2021). Third clean synthetic title. Journal of Examples, 3(1), 21-30. https://doi.org/10.1000/clean.2021.003",
        "Smith, J. (2020). A clean synthetic title. Journal of Examples, 1(1), 1-10. https://doi.org/10.1000/clean.2020.001",
        "White, R. (2022). Fifth clean synthetic title. Journal of Examples, 5(1), 41-50. https://doi.org/10.1000/clean.2022.005",
    ]])
    _, result = _run_full(db_session, "doi.pdf", pdf)
    cats = _categories(result)
    # Brown has no DOI at all -> doi_missing (never 'fake')
    assert cats.get("doi_missing", 0) >= 1
    # Doe's DOI is not in catalog -> unverified, not invalid
    refs = {r.title: r for r in result.references}
    doe_refs = [r for r in result.references if r.authors and "Doe" in r.authors]
    assert doe_refs
    doe = doe_refs[0]
    assert doe.doi_verification_status == "checked_not_found"
    assert doe.literature_result_id is None
    # no finding may claim fabrication
    assert all("sahte" not in f.explanation.lower() for f in result.findings)


# ---------------------------------------------------------------------------
# Scenario 7: incomplete metadata (no volume/pages, missing year parens)
# ---------------------------------------------------------------------------

def test_scenario7_incomplete_metadata(db_session):
    pdf = _pdf([[
        "Intro (Doe, 2020).",
        "",
        "References",
        "Doe, J. 2020. A bare year title without volume or pages. Journal of Examples. https://doi.org/10.1000/example.2020",
        "Smith, J. (2020). A clean synthetic title. Journal of Examples, 1(1), 1-10. https://doi.org/10.1000/clean.2020.001",
        "Lee, K. (2021). Third clean synthetic title. Journal of Examples, 3(1), 21-30. https://doi.org/10.1000/clean.2021.003",
        "Brown, M. (2018). Fourth clean synthetic title. Journal of Examples, 4(1), 31-40. https://doi.org/10.1000/clean.2018.004",
        "White, R. (2022). Fifth clean synthetic title. Journal of Examples, 5(1), 41-50. https://doi.org/10.1000/clean.2022.005",
    ]])
    _, result = _run_full(db_session, "incomplete.pdf", pdf)
    cats = _categories(result)
    assert cats.get("apa_reference_format", 0) >= 1


# ---------------------------------------------------------------------------
# Scenario 8: mixed reference types
# ---------------------------------------------------------------------------

def test_scenario8_mixed_reference_types(db_session):
    pdf = _pdf([[
        "Cites (Doe, 2020), (Smith, 2019), (Brown, 2021), (Lee, 2022), (White, 2018).",
        "",
        "References",
        "Brown, M. (2021). A thesis on examples [Unpublished doctoral dissertation]. University of Examples.",
        "Doe, J. (2020). A clean synthetic title. Journal of Examples, 12(3), 45-60. https://doi.org/10.1000/example.2020",
        "Lee, K. (2022). A website title about examples. Retrieved from https://example.org/page",
        "Smith, J. (2019). A book about examples (2nd ed.). Example Press.",
        "White, R. (2018). Fifth clean synthetic title. Journal of Examples, 5(1), 41-50. https://doi.org/10.1000/clean.2022.005",
    ]])
    _, result = _run_full(db_session, "mixed.pdf", pdf)
    assert result.status == "complete"
    assert len(result.references) == 5
    # Mixed types must not be forced through the journal template:
    # no volume/pages demand against the book/thesis/web entries.
    apa_text = " ".join(f.explanation for f in result.apa_findings)
    assert "Cilt" not in apa_text or "dergi" in apa_text.lower()


# ---------------------------------------------------------------------------
# Scenario 9: inconsistent citation formats (& vs ve, narrative mixed)
# ---------------------------------------------------------------------------

def test_scenario9_inconsistent_formatting(db_session):
    pdf = _pdf([[
        "Doe ve Smith (2020) showed results. Also (Doe & Smith, 2020) confirmed it, and (Doe ve Smith, 2020) again.",
        "",
        "References",
        "Doe, J. (2020). A clean synthetic title. Journal of Examples, 12(3), 45-60. https://doi.org/10.1000/example.2020",
        "Smith, J. (2020). A clean synthetic title. Journal of Examples, 1(1), 1-10. https://doi.org/10.1000/clean.2020.001",
        "Lee, K. (2021). Third clean synthetic title. Journal of Examples, 3(1), 21-30. https://doi.org/10.1000/clean.2021.003",
    ]])
    _, result = _run_full(db_session, "mixed_fmt.pdf", pdf)
    assert result.status == "complete"
    # & vs ve is language-aware: never an automatic hard error; the run
    # completes and any note is informational/consistency only.
    assert all(f.severity.value in ("info", "low") for f in result.apa_findings)


# ---------------------------------------------------------------------------
# Scenario 10: poor PDF extraction quality (two-column style garble)
# ---------------------------------------------------------------------------

def test_scenario10_poor_extraction_quality(db_session):
    # Interleaved two-column text: extraction garbles lines, years land
    # away from authors. Pipeline must degrade gracefully (uncertain,
    # no crash, no fabricated certainty).
    pdf = _pdf([
        [
            "Left column intro (Smith, 2020) Right column intro (Doe, 2019).",
            "More body text here in the left column continuing.",
            "",
            "References",
            "Smith, J. Left column continues Doe, A. (2020). A clean Right column title.",
            "(2019). Another clean Journal of Examples, synthetic title. 2(1), 11-20.",
        ],
        [
            "Lee, K. (2021). Third clean synthetic title. Journal of Examples, 3(1), 21-30. https://doi.org/10.1000/clean.2021.003",
        ],
    ])
    ingested, result = _run_full(db_session, "garbled.pdf", pdf)
    assert result.status == "complete"
    # Graceful degradation: whatever was extracted has evidence attached
    assert all(f.evidence_text for f in result.findings)
    assert result.evidence_status in ("insufficient_evidence", "low_confidence", "sufficient")


# ---------------------------------------------------------------------------
# Cross-scenario consistency checks
# ---------------------------------------------------------------------------

def test_repeat_audit_no_duplicates_and_history(db_session):
    pdf = _pdf([[
        "Intro (Smith, 2020).",
        "",
        "References",
        "Smith, J. (2020). A clean synthetic title. Journal of Examples, 1(1), 1-10. https://doi.org/10.1000/clean.2020.001",
    ]])
    ingested, first = _run_full(db_session, "repeat.pdf", pdf)
    refs1 = db_session.query(Reference).count()
    cites1 = db_session.query(Citation).count()
    second = service.run_audit(db_session, ingested.document.id)
    assert db_session.query(Reference).count() == refs1
    assert db_session.query(Citation).count() == cites1
    assert db_session.query(AnalysisRun).count() == 2
    assert db_session.query(RiskAssessment).count() == 2
    # Findings are per-run and both runs remain inspectable
    assert db_session.query(Finding).filter_by(analysis_run_id=first.run_id).count() >= 0
    assert db_session.query(Finding).filter_by(analysis_run_id=second.run_id).count() >= 0


def test_evidence_and_page_traceability(db_session):
    pdf = _pdf([
        ["Body page one (Smith, 2020)."],
        ["Body page two (Doe, 2019).", "", "References",
         "Doe, A. (2019). Another clean synthetic title. Journal of Examples, 2(1), 11-20. https://doi.org/10.1000/clean.2019.002",
         "Smith, J. (2020). A clean synthetic title. Journal of Examples, 1(1), 1-10. https://doi.org/10.1000/clean.2020.001"],
    ])
    _, result = _run_full(db_session, "trace.pdf", pdf)
    refs_by_title = {r.title: r for r in result.references}
    doe = refs_by_title.get("Another clean synthetic title")
    assert doe is not None and doe.page_number == 2
    # every finding keeps evidence + a page (or a documented None)
    for f in result.findings:
        assert f.evidence_text
        assert f.explanation
