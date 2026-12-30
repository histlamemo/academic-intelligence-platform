"""Stage 4 Step 2 tests: citation-to-reference matching rules."""

from __future__ import annotations

from aip.audit.citations import (
    ExtractedCitation,
    manual_reject,
    manual_verify,
    match_citation,
    persist_citations,
)
from aip.models import (
    Citation,
    CitationMatchCandidate,
    Document,
    DocumentPage,
    MatchStatus,
    Reference,
)


def _ref(session, doc_id, authors, year, title="T"):
    ref = Reference(
        document_id=doc_id,
        raw_text=f"{authors} ({year}). {title}.",
        original_extracted_text=f"{authors} ({year}). {title}.",
        authors=authors,
        year=year,
        title=title,
    )
    session.add(ref)
    session.flush()
    return ref


def _doc_with_body(session, body: str, sha="1" * 64):
    doc = Document(filename="p.pdf", sha256=sha, page_count=1, status="ready")
    session.add(doc)
    session.flush()
    session.add(DocumentPage(document_id=doc.id, page_number=1,
                             extracted_text=body, character_count=len(body)))
    session.commit()
    return doc


def test_stored_damaged_citation_migrates_without_duplication(db_session):
    """Rows stored before glyph repair hold damaged cited_text.

    persist_citations must match them by repaired identity, migrate
    the stored text, and never create a duplicate row (owner UAT:
    '(Laup6̃chler et al. 2023)' still showed damaged in citation list).
    """
    damaged_body = "Text (Laup6̃chler et al., 2023) and (Smith, 2020)."
    doc = _doc_with_body(db_session, damaged_body, sha="7" * 64)
    _ref(db_session, doc.id, "Smith, J.", 2020)
    db_session.commit()

    persist_citations(db_session, doc.id)
    db_session.commit()
    first_count = db_session.query(Citation).count()
    texts = {c.cited_text for c in db_session.query(Citation).all()}
    assert any("Laupichler" in t for t in texts), texts

    # Second run: still the same rows (no duplicates from identity drift)
    persist_citations(db_session, doc.id)
    db_session.commit()
    assert db_session.query(Citation).count() == first_count


def test_exact_surname_and_year_matches(db_session):
    doc = _doc_with_body(db_session, "Text (Smith, 2020).")
    ref = _ref(db_session, doc.id, "Smith, J.", 2020)
    db_session.commit()
    cite = ExtractedCitation("(Smith, 2020)", "Smith", 2020, 1)
    status, matched, _ = match_citation(cite, [ref])
    assert status == MatchStatus.MATCHED.value
    assert matched is ref


def test_surname_only_never_certain(db_session):
    doc = _doc_with_body(db_session, "Text (Smith, 1999).")
    ref = _ref(db_session, doc.id, "Smith, J.", 2020)  # different year
    db_session.commit()
    cite = ExtractedCitation("(Smith, 1999)", "Smith", 1999, 1)
    status, matched, candidates = match_citation(cite, [ref])
    assert matched is None
    assert status == MatchStatus.UNCERTAIN.value
    assert candidates and candidates[0][0] is ref


def test_same_surname_multiple_years_uncertain(db_session):
    doc = _doc_with_body(db_session, "Text.")
    r1 = _ref(db_session, doc.id, "Smith, J.", 2019)
    r2 = _ref(db_session, doc.id, "Smith, J.", 2021)
    db_session.commit()
    cite = ExtractedCitation("(Smith, 2020)", "Smith", 2020, 1)
    status, matched, candidates = match_citation(cite, [r1, r2])
    assert status == MatchStatus.UNCERTAIN.value
    assert matched is None
    assert len(candidates) == 2


def test_no_candidate_is_unmatched(db_session):
    doc = _doc_with_body(db_session, "Text.")
    ref = _ref(db_session, doc.id, "Doe, A.", 2019)
    db_session.commit()
    cite = ExtractedCitation("(Ghost, 1999)", "Ghost", 1999, 1)
    status, matched, candidates = match_citation(cite, [ref])
    assert status == MatchStatus.UNMATCHED.value
    assert matched is None and candidates == []


def test_persist_creates_candidates_for_uncertain(db_session):
    doc = _doc_with_body(db_session, "Text (Smith, 2020).", sha="2" * 64)
    _ref(db_session, doc.id, "Smith, J.", 2019)
    _ref(db_session, doc.id, "Smith, J.", 2021)
    db_session.commit()
    persist_citations(db_session, doc.id)
    db_session.commit()
    cites = db_session.query(Citation).all()
    assert len(cites) == 1
    assert cites[0].match_status == MatchStatus.UNCERTAIN.value
    assert db_session.query(CitationMatchCandidate).count() == 2


def test_reprocessing_is_idempotent(db_session):
    doc = _doc_with_body(db_session, "Text (Smith, 2020) and (Ghost, 1999).", sha="3" * 64)
    _ref(db_session, doc.id, "Smith, J.", 2020)
    db_session.commit()
    first = persist_citations(db_session, doc.id)
    db_session.commit()
    second = persist_citations(db_session, doc.id)
    db_session.commit()
    assert first == 2
    assert second == 0  # nothing new inserted
    assert db_session.query(Citation).count() == 2


def test_manual_verify_preserved_and_history_kept(db_session):
    doc = _doc_with_body(db_session, "Text (Smith, 2020).", sha="4" * 64)
    r2019 = _ref(db_session, doc.id, "Smith, J.", 2019)
    r2021 = _ref(db_session, doc.id, "Smith, J.", 2021)
    db_session.commit()
    persist_citations(db_session, doc.id)
    db_session.commit()
    cite = db_session.query(Citation).one()
    manual_verify(db_session, cite.id, r2021.id)
    db_session.commit()

    persist_citations(db_session, doc.id)  # re-run must not overwrite
    db_session.commit()
    refreshed = db_session.get(Citation, cite.id)
    assert refreshed.match_status == MatchStatus.MANUALLY_VERIFIED.value
    assert refreshed.reference_id == r2021.id
    assert refreshed.match_method == "manual"
    # Automatic candidate history still present
    assert db_session.query(CitationMatchCandidate).count() == 2


def test_manual_reject_preserved(db_session):
    doc = _doc_with_body(db_session, "Text (Smith, 2020).", sha="5" * 64)
    _ref(db_session, doc.id, "Smith, J.", 2020)
    db_session.commit()
    persist_citations(db_session, doc.id)
    db_session.commit()
    cite = db_session.query(Citation).one()
    manual_reject(db_session, cite.id)
    db_session.commit()
    persist_citations(db_session, doc.id)
    db_session.commit()
    refreshed = db_session.get(Citation, cite.id)
    assert refreshed.match_status == MatchStatus.MANUALLY_REJECTED.value
    assert refreshed.reference_id is None
