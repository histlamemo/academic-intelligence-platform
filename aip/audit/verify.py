"""DOI and bibliographic verification of references (Stage 4, Step 3).

Deterministic; no LLM. Order: DOI cache -> Crossref -> OpenAlex.
Only the DOI (never document text) is ever sent to external services.

User-facing states (exactly three):
* "verified"   — record found, metadata agrees.
* "partial"    — record found, some field disagrees (or title alone
  disagrees strongly); needs review, never high-severity by itself.
* "unverified" — could not verify: no record found, or the check could
  not be completed (network). A network failure is NEVER evidence a
  DOI is invalid.

Internal enum (unchanged): verified_match / checked_not_found /
not_checked / not_applicable / manually_reviewed. The partial state is
stored as verified_match + an outcome note describing the mismatch.

Metadata conflict (category doi_metadata_conflict, high) requires a
STRONG title disagreement TOGETHER with an independent author-surname
or year disagreement. Title difference alone never yields high.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from aip import models
from aip.audit.citations import _first_surname, _fold
from aip.literature import cache, crossref, openalex
from aip.literature.client import LiteratureUnavailable
from aip.literature.schemas import LiteratureRecord

# Title similarity bands (token-set Jaccard on folded tokens).
SIM_HIGH = 0.8       # >= -> likely same work
SIM_MODERATE = 0.5   # >= -> partial agreement; below -> strong disagreement


@dataclass
class VerificationOutcome:
    reference_id: int
    status: str            # enum value written to the row
    user_state: str        # "verified" | "partial" | "unverified"
    is_conflict: bool
    outcome_text: str
    literature_result_id: int | None


def _title_tokens(title: str | None) -> set[str]:
    if not title:
        return set()
    folded = _fold(title)
    return {t for t in re.split(r"[^a-z0-9çğıöşü]+", folded) if t}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _surname_candidates(name_text: str) -> set[str]:
    """Candidate surnames for one author name string.

    References use APA order ("Doe, J." -> surname first); API records
    use display order ("Jane Doe" -> surname last). Taking both the
    first and last non-initial tokens avoids mistaking a given name
    for a surname (the root cause of false conflicts in Milestone 3).
    """
    cleaned = name_text.strip()
    if not cleaned:
        return set()
    # Drop initials like "J." / "J" tokens.
    tokens = [
        _fold(t.strip(".,;:"))
        for t in re.split(r"[\s,]+", cleaned)
        if t.strip(".,;:") and len(t.strip(".,;:")) > 1
    ]
    tokens = [t for t in tokens if t not in {"ve", "and", "et", "al", "vd"}]
    if not tokens:
        return set()
    return {tokens[0], tokens[-1]}


def _surname_set(authors_text: str | None, author_list: list[str]) -> set[str]:
    """All candidate surnames from a reference string and/or record list."""
    result: set[str] = set()
    if authors_text:
        for part in re.split(r"[;]", authors_text):
            result |= _surname_candidates(part)
    for name in author_list:
        result |= _surname_candidates(name)
    # Keep the citation module's first-surname for reference-side compat.
    if authors_text:
        first = _first_surname(authors_text.split(";")[0])
        if first:
            result.add(_fold(first))
    return result


def _compare(reference: models.Reference, record: LiteratureRecord) -> tuple[str, bool, str]:
    """Return (user_state, is_conflict, explanation) for a found record."""
    sim = _jaccard(_title_tokens(reference.title), _title_tokens(record.title))
    ref_surnames = _surname_set(reference.authors, [])
    rec_surnames = _surname_set(None, record.authors)
    surname_match = bool(ref_surnames & rec_surnames) if (ref_surnames and rec_surnames) else None
    year_match = (reference.year == record.year) if (reference.year and record.year) else None

    disagreements: list[str] = []
    if sim < SIM_MODERATE:
        disagreements.append("başlık güçlü biçimde ayrışıyor")
    elif sim < SIM_HIGH:
        disagreements.append("başlık kısmen ayrışıyor")
    if surname_match is False:
        disagreements.append("yazar soyadı çelişiyor")
    if year_match is False:
        disagreements.append("yayın yılı çelişiyor")

    strong_title_disagreement = sim < SIM_MODERATE
    independent_disagreement = (surname_match is False) or (year_match is False)
    is_conflict = strong_title_disagreement and independent_disagreement

    if is_conflict:
        return "partial", True, (
            "DOI kaydı bulundu ancak başlık ile birlikte yazar/yıl bilgisi de "
            "çelişiyor: " + "; ".join(disagreements) + "."
        )
    if not disagreements:
        return "verified", False, "Kayıt bulundu; başlık, yazar ve yıl uyumlu."
    return "partial", False, (
        "Kayıt bulundu ancak bazı alanlar ayrışıyor: "
        + "; ".join(disagreements) + ". İncelemeniz önerilir."
    )


def verify_reference(session: Session, reference: models.Reference) -> VerificationOutcome:
    """Verify one reference. DOI-less references are never queried."""
    if not reference.doi_normalized:
        # No DOI: never query external services, and never treat this as
        # a network/verification failure. Persist the enum state.
        reference.doi_verification_status = models.DoiVerificationStatus.NOT_APPLICABLE.value
        reference.doi_verification_method = None
        reference.doi_verification_outcome = "DOI yok; doğrulama yapılmadı."
        return VerificationOutcome(
            reference_id=reference.id,
            status=models.DoiVerificationStatus.NOT_APPLICABLE.value,
            user_state="unverified",
            is_conflict=False,
            outcome_text="DOI yok; doğrulama yapılmadı.",
            literature_result_id=None,
        )

    doi = reference.doi_normalized
    record: LiteratureRecord | None = None
    row_id: int | None = None
    network_failed = False

    # 1) Cache first
    cached = cache.get_by_doi(session, doi)
    if cached is not None:
        row_id = cached.id
        record = LiteratureRecord(
            source=cached.source,
            external_id=cached.external_id,
            doi_normalized=cached.doi_normalized,
            title=cached.title,
            authors=cached.authors or [],
            year=cached.year,
            venue=cached.venue,
            raw=cached.raw_json or {},
        )

    # 2) Crossref, then OpenAlex with fallback
    if record is None:
        for getter in (crossref.get_by_doi, openalex.get_by_doi):
            try:
                found = getter(doi)
            except LiteratureUnavailable:
                network_failed = True
                continue
            if found is not None:
                record = found
                break

    if record is None:
        if network_failed:
            reference.doi_verification_status = models.DoiVerificationStatus.NOT_CHECKED.value
            reference.doi_verification_method = "crossref+openalex"
            reference.doi_verification_outcome = (
                "Kontrol tamamlanamadı (ağ/servis hatası); DOI geçersiz sayılmaz."
            )
            return VerificationOutcome(
                reference.id,
                models.DoiVerificationStatus.NOT_CHECKED.value,
                "unverified",
                False,
                "Ağ hatası; doğrulanamadı.",
                None,
            )
        reference.doi_verification_status = models.DoiVerificationStatus.CHECKED_NOT_FOUND.value
        reference.doi_verification_method = "crossref+openalex"
        reference.doi_verification_outcome = (
            "DOI kayıtlı kaynaklarda bulunamadı; kaynak geçersiz sayılmaz, "
            "ek katalog kontrolü veya manuel inceleme yapılabilir."
        )
        return VerificationOutcome(
            reference.id,
            models.DoiVerificationStatus.CHECKED_NOT_FOUND.value,
            "unverified",
            False,
            "Kayıt bulunamadı.",
            None,
        )

    # Found: upsert into cache (idempotent) and compare metadata
    row = cache.upsert_record(session, record)
    row_id = row.id
    user_state, is_conflict, explanation = _compare(reference, record)

    reference.doi_verification_status = models.DoiVerificationStatus.VERIFIED_MATCH.value
    reference.doi_verification_method = record.source
    reference.doi_verification_outcome = explanation
    reference.literature_result_id = row.id
    return VerificationOutcome(
        reference.id,
        models.DoiVerificationStatus.VERIFIED_MATCH.value,
        user_state,
        is_conflict,
        explanation,
        row.id,
    )


def verify_document(session: Session, document_id: int) -> list[VerificationOutcome]:
    """Verify all DOI-bearing references of a document (cache-first,
    idempotent: re-runs reuse cached rows and only refresh statuses)."""
    references = session.scalars(
        select(models.Reference).where(models.Reference.document_id == document_id)
    ).all()
    outcomes: list[VerificationOutcome] = []
    for reference in references:
        if reference.review_status == models.ReviewStatus.EXCLUDED.value:
            continue
        outcomes.append(verify_reference(session, reference))
    session.commit()
    return outcomes
