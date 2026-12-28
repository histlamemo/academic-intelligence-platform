"""Stage 4 Step 3 tests: DOI verification (all clients mocked, no network)."""

from __future__ import annotations

import pytest

from aip.audit import verify as verify_mod
from aip.literature.client import LiteratureUnavailable
from aip.literature.schemas import LiteratureRecord
from aip.models import Document, DoiVerificationStatus, LiteratureResult, Reference


def _record(**over) -> LiteratureRecord:
    base = dict(
        source="crossref",
        external_id="10.1000/example.2020",
        doi_normalized="10.1000/example.2020",
        title="A clean synthetic title",
        authors=["Jane Doe"],
        year=2020,
        venue="Journal of Examples",
        raw={"DOI": "10.1000/example.2020"},
    )
    base.update(over)
    return LiteratureRecord(**base)


def _doc(session, sha="6" * 64):
    doc = Document(filename="p.pdf", sha256=sha, page_count=1, status="ready")
    session.add(doc)
    session.flush()
    return doc


def _ref(session, doc_id, doi="10.1000/example.2020", title="A clean synthetic title",
         authors="Doe, J.", year=2020):
    ref = Reference(
        document_id=doc_id,
        raw_text="entry",
        original_extracted_text="entry",
        authors=authors,
        title=title,
        year=year,
        doi_normalized=doi,
    )
    session.add(ref)
    session.flush()
    return ref


def _mock(monkeypatch, crossref_result=None, openalex_result=None, crossref_exc=None, openalex_exc=None):
    calls = {"crossref": 0, "openalex": 0}

    def fake_crossref(doi):
        calls["crossref"] += 1
        if crossref_exc:
            raise crossref_exc
        return crossref_result

    def fake_openalex(doi):
        calls["openalex"] += 1
        if openalex_exc:
            raise openalex_exc
        return openalex_result

    monkeypatch.setattr(verify_mod.crossref, "get_by_doi", fake_crossref)
    monkeypatch.setattr(verify_mod.openalex, "get_by_doi", fake_openalex)
    return calls


def test_verified_state_and_link(db_session, monkeypatch):
    doc = _doc(db_session)
    ref = _ref(db_session, doc.id)
    db_session.commit()
    _mock(monkeypatch, crossref_result=_record())
    out = verify_mod.verify_reference(db_session, ref)
    db_session.commit()
    assert out.user_state == "verified"
    assert out.is_conflict is False
    assert ref.doi_verification_status == DoiVerificationStatus.VERIFIED_MATCH.value
    assert ref.literature_result_id is not None
    assert db_session.query(LiteratureResult).count() == 1


def test_cache_hit_skips_network(db_session, monkeypatch):
    doc = _doc(db_session, sha="7" * 64)
    ref = _ref(db_session, doc.id)
    db_session.add(LiteratureResult(
        source="crossref", external_id="10.1000/example.2020",
        doi_normalized="10.1000/example.2020", title="A clean synthetic title",
        authors=["Jane Doe"], year=2020,
    ))
    db_session.commit()
    calls = _mock(monkeypatch)  # both getters would fail if called
    out = verify_mod.verify_reference(db_session, ref)
    assert out.user_state == "verified"
    assert calls == {"crossref": 0, "openalex": 0}


def test_crossref_miss_falls_back_to_openalex(db_session, monkeypatch):
    doc = _doc(db_session, sha="8" * 64)
    ref = _ref(db_session, doc.id)
    db_session.commit()
    calls = _mock(monkeypatch, crossref_result=None,
                  openalex_result=_record(source="openalex", external_id="W1"))
    out = verify_mod.verify_reference(db_session, ref)
    assert out.user_state == "verified"
    assert calls == {"crossref": 1, "openalex": 1}
    assert ref.doi_verification_method == "openalex"


def test_title_only_difference_is_partial_not_conflict(db_session, monkeypatch):
    doc = _doc(db_session, sha="9" * 64)
    ref = _ref(db_session, doc.id, title="Completely different words about other things")
    db_session.commit()
    _mock(monkeypatch, crossref_result=_record())
    out = verify_mod.verify_reference(db_session, ref)
    assert out.user_state == "partial"
    assert out.is_conflict is False  # title alone never high-severity


def test_conflict_requires_title_plus_author_or_year(db_session, monkeypatch):
    doc = _doc(db_session, sha="a" * 64)
    ref = _ref(db_session, doc.id,
               title="Completely different words about other things",
               authors="Smith, J.", year=1999)
    db_session.commit()
    _mock(monkeypatch, crossref_result=_record())
    out = verify_mod.verify_reference(db_session, ref)
    assert out.is_conflict is True
    assert out.user_state == "partial"
    assert ref.doi_verification_status == DoiVerificationStatus.VERIFIED_MATCH.value


def test_not_found_is_unverified_not_invalid(db_session, monkeypatch):
    doc = _doc(db_session, sha="b" * 64)
    ref = _ref(db_session, doc.id)
    db_session.commit()
    _mock(monkeypatch, crossref_result=None, openalex_result=None)
    out = verify_mod.verify_reference(db_session, ref)
    assert out.user_state == "unverified"
    assert ref.doi_verification_status == DoiVerificationStatus.CHECKED_NOT_FOUND.value
    assert "geçersiz sayılmaz" in ref.doi_verification_outcome


def test_network_failure_distinct_from_not_found(db_session, monkeypatch):
    doc = _doc(db_session, sha="c" * 64)
    ref = _ref(db_session, doc.id)
    db_session.commit()
    _mock(monkeypatch,
          crossref_exc=LiteratureUnavailable("network_error"),
          openalex_exc=LiteratureUnavailable("network_error"))
    out = verify_mod.verify_reference(db_session, ref)
    assert out.user_state == "unverified"
    assert ref.doi_verification_status == DoiVerificationStatus.NOT_CHECKED.value
    assert out.is_conflict is False


def test_doi_less_reference_never_queried(db_session, monkeypatch):
    doc = _doc(db_session, sha="d" * 64)
    ref = _ref(db_session, doc.id, doi=None)
    db_session.commit()
    calls = _mock(monkeypatch, crossref_result=_record())
    out = verify_mod.verify_reference(db_session, ref)
    assert calls == {"crossref": 0, "openalex": 0}
    assert ref.doi_verification_status == DoiVerificationStatus.NOT_APPLICABLE.value


def test_partial_year_mismatch(db_session, monkeypatch):
    doc = _doc(db_session, sha="e" * 64)
    ref = _ref(db_session, doc.id, year=2018)  # record says 2020
    db_session.commit()
    _mock(monkeypatch, crossref_result=_record())
    out = verify_mod.verify_reference(db_session, ref)
    assert out.user_state == "partial"
    assert out.is_conflict is False


def test_verify_document_idempotent(db_session, monkeypatch):
    doc = _doc(db_session, sha="f" * 64)
    _ref(db_session, doc.id)
    _ref(db_session, doc.id, doi="10.1000/other.2021", title="Other title here",
         authors="Lee, K.", year=2021)
    db_session.commit()
    calls = _mock(monkeypatch, crossref_result=_record())
    verify_mod.verify_document(db_session, doc.id)
    cache_count = db_session.query(LiteratureResult).count()
    verify_mod.verify_document(db_session, doc.id)
    # Second run: cache hit -> no new rows, no extra network calls for the
    # first DOI; the second reference reuses the same mocked record row.
    assert db_session.query(LiteratureResult).count() == cache_count
    assert calls["crossref"] >= 1
