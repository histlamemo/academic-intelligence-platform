"""Stage 4 Step 4 tests: APA 7 audit rules + false-positive protections."""

from __future__ import annotations

from types import SimpleNamespace

from aip.audit.apa import CoverageReport, audit_document, audit_reference, run_apa_audit


def ref(rid=1, raw="", authors="Doe, J.", year=2020, title="A clean synthetic title",
        doi="10.1000/example.2020", confidence=0.9):
    return SimpleNamespace(
        id=rid, raw_text=raw, authors=authors, year=year, title=title,
        doi_normalized=doi, parse_confidence=confidence,
    )


JOURNAL_RAW = (
    "Doe, J. (2020). A clean synthetic title. Journal of Examples, 12(3), 45-60. "
    "https://doi.org/10.1000/example.2020"
)


def categories(findings):
    return [f.category for f in findings]


def test_correct_journal_article_no_violations():
    cov = CoverageReport()
    findings = audit_reference(ref(raw=JOURNAL_RAW), cov)
    assert findings == []
    assert cov.skipped == []


def test_bad_author_format_flagged():
    cov = CoverageReport()
    findings = audit_reference(ref(raw="Jane Doe (2020). Title. Journal, 1(1), 1-2.", authors="Jane Doe"), cov)
    assert any("Yazar" in f.explanation for f in findings)


def test_missing_year_flagged():
    cov = CoverageReport()
    findings = audit_reference(ref(raw="Doe, J. Title without year. Journal, 1(1), 1-2.", year=None), cov)
    assert any("Yıl" in f.explanation for f in findings)


def test_missing_year_parentheses_flagged():
    cov = CoverageReport()
    findings = audit_reference(ref(raw="Doe, J. 2020. Title. Journal, 1(1), 1-2.", year=2020), cov)
    assert any("parantez" in f.explanation for f in findings)


def test_doi_not_url_format_flagged():
    raw = "Doe, J. (2020). A clean synthetic title. Journal of Examples, 12(3), 45-60. 10.1000/example.2020"
    cov = CoverageReport()
    findings = audit_reference(ref(raw=raw), cov)
    assert any("URL" in f.explanation for f in findings)


def test_book_reference_no_journal_requirements():
    raw = "Doe, J. (2020). A book title (2nd ed.). Publisher."
    cov = CoverageReport()
    findings = audit_reference(ref(raw=raw, doi=None), cov)
    # book: must NOT demand volume/pages like a journal article
    assert all("cilt" not in f.explanation.lower() and "sayfa aralığı" not in f.explanation.lower() for f in findings)


def test_thesis_reference_not_journal_template():
    raw = "Doe, J. (2020). A thesis title [Unpublished doctoral dissertation]. University of Examples."
    cov = CoverageReport()
    findings = audit_reference(ref(raw=raw, doi=None), cov)
    assert all("cilt" not in f.explanation.lower() for f in findings)


def test_corporate_author_accepted():
    cov = CoverageReport()
    findings = audit_reference(
        ref(raw="Türkiye İstatistik Kurumu. (2020). Rapor başlığı. Kurum.", authors="Türkiye İstatistik Kurumu", doi=None),
        cov,
    )
    assert all("Yazar" not in f.explanation for f in findings)


def test_low_confidence_fields_skipped_not_flagged():
    cov = CoverageReport()
    findings = audit_reference(
        ref(raw="garbage", authors="Jane Doe", year=None, confidence=0.3), cov,
    )
    assert findings == []  # no violations from unreliable fields
    assert cov.skipped  # but reported as skipped, never silent


def test_italics_never_claimed():
    cov = CoverageReport()
    findings = audit_reference(ref(raw=JOURNAL_RAW), cov)
    assert all("italik" not in f.explanation.lower() for f in findings)


def test_ampersand_in_turkish_parenthetical_not_error():
    refs = [ref(raw="Doe, J. (2020). Başlık. Dergi, 1(1), 1-2. https://doi.org/10.1000/x",
                authors="Doe, J.")]
    cites = [SimpleNamespace(cited_text="(Doe & Smith, 2020)", reference_id=1)]
    findings = audit_document(refs, cites, CoverageReport())
    assert all("rule:narrative_ampersand" != f.unit_key for f in findings)


def test_narrative_ampersand_noted():
    refs = [ref(raw="Doe, J. (2020). Başlık ve kaynakça. Dergi, 1(1), 1-2.", authors="Doe, J.")]
    cites = [SimpleNamespace(cited_text="Doe & Smith (2020)", reference_id=1)]
    findings = audit_document(refs, cites, CoverageReport())
    assert any(f.unit_key == "rule:narrative_ampersand" for f in findings)


def test_bibliography_order_checked():
    refs = [
        ref(rid=1, raw="Zephyr, A. (2020). T1. Journal, 1(1), 1-2.", authors="Zephyr, A."),
        ref(rid=2, raw="Alpha, B. (2021). T2. Journal, 1(1), 1-2.", authors="Alpha, B."),
    ]
    findings = audit_document(refs, [], CoverageReport())
    assert any(f.unit_key == "rule:bibliography_order" for f in findings)


def test_same_author_year_needs_suffix():
    refs = [
        ref(rid=1, raw="Doe, J. (2020). First title. Journal, 1(1), 1-2.", authors="Doe, J.", year=2020),
        ref(rid=2, raw="Doe, J. (2020). Second title. Journal, 1(1), 3-4.", authors="Doe, J.", year=2020),
    ]
    findings = audit_document(refs, [], CoverageReport())
    assert any(f.unit_key == "rule:same_author_year_suffix" for f in findings)


def test_unknown_type_flagged_for_review_not_template():
    cov = CoverageReport()
    findings = audit_reference(ref(raw="Doe, J. (2020). Something. Something else.", doi=None), cov)
    assert any("inceleme gerektirir" in f.explanation for f in findings)


def test_evidence_and_ids_preserved():
    cov = CoverageReport()
    findings = audit_reference(ref(raw="Jane Doe (2020). Title. Journal, 1(1), 1-2.", authors="Jane Doe"), cov)
    assert findings
    f = findings[0]
    assert f.evidence_text
    assert f.unit_key == "ref:1"
    assert f.reference_id == 1
    assert f.category == "apa_reference_format"
    assert f.severity.value == "low"


def test_run_apa_audit_end_to_end():
    refs = [ref(raw=JOURNAL_RAW)]
    cites = [SimpleNamespace(cited_text="(Doe, 2020)", reference_id=1)]
    findings, cov = run_apa_audit(refs, cites)
    assert set(categories(findings)) <= {"apa_reference_format", "apa_document_level"}
