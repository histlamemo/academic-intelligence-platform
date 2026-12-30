"""In-text APA citation extraction and reference matching (Stage 4, Step 2).

Deterministic rules only (no LLM, no fuzzy matching):
* Parenthetical: (Author, 2020), (Author & Andere, 2020),
  (Author ve Yazar, 2020), multiple (A, 2020; B, 2019),
  secondary (as cited in ... / akt. ...).
* Narrative: Author (2020), Author ve Yazar (2020).
* Bibliography section text is excluded from the scan.
* Matching requires surname AND year together; surname alone never
  counts as a certain match. Multiple/year-mismatched candidates make
  the citation `uncertain` with stored CitationMatchCandidate rows.
* Re-processing is idempotent: existing citations are matched by their
  identity key (cited_text + page_number); manually verified/rejected
  rows are never overwritten, and candidate history is preserved.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from aip import models
from aip.audit.references import _find_heading, _normalize_pages

_YEAR = r"((?:19|20)\d\d)"
_PAREN_RE = re.compile(r"\(([^()]*)\)")
_NARRATIVE_RE = re.compile(
    r"([A-ZÇĞİÖŞÜ][\wÇĞİÖŞÜçğıöşü'’-]*(?:\s+(?:ve|&|and)\s+[A-ZÇĞİÖŞÜ][\wÇĞİÖŞÜçğıöşü'’-]*)?(?:\s+vd\.?)?)\s*\(" + _YEAR + r"\)"
)
_SECONDARY_MARKERS = ("akt.", "as cited in", "qtd. in")


@dataclass
class ExtractedCitation:
    cited_text: str
    surname: str | None
    year: int | None
    page_number: int | None
    is_secondary: bool = False

    @property
    def identity_key(self) -> tuple[str, int | None]:
        return (self.cited_text, self.page_number)


def _fold(value: str) -> str:
    """Case/diacritic-insensitive fold for surname comparison."""
    lowered = value.casefold()
    decomposed = unicodedata.normalize("NFKD", lowered)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def _first_surname(author_part: str) -> str | None:
    part = author_part.strip()
    if not part:
        return None
    # "Smith, J." / "Smith ve Jones" / "Smith & Jones" / "Smith vd."
    part = re.split(r"\s*(?:,|ve\b|&|and\b)\s*", part)[0]
    part = part.replace("vd.", "").replace("et al.", "").strip()
    tokens = [t for t in re.split(r"\s+", part) if t and not t[0].isdigit()]
    if not tokens:
        return None
    return tokens[0].strip(".,;:")


def _parse_parenthetical(inner: str, page_number: int | None) -> list[ExtractedCitation]:
    """Parse the inside of one (...) group into zero+ citations."""
    results: list[ExtractedCitation] = []
    lowered = inner.lower()
    is_secondary = any(m in lowered for m in _SECONDARY_MARKERS)
    # Multiple citations separated by ';'
    segments = [s.strip() for s in inner.split(";")]
    for segment in segments:
        year_match = re.search(_YEAR, segment)
        if not year_match:
            continue
        year = int(year_match.group(1))
        author_part = segment[: year_match.start()].rstrip(", ").strip()
        # Strip leading secondary prefixes like "akt. Smith" remnants
        author_part = re.sub(r"^(akt\.|as cited in)\s*", "", author_part, flags=re.IGNORECASE)
        surname = _first_surname(author_part)
        if surname is None:
            continue
        results.append(
            ExtractedCitation(
                cited_text=f"({inner.strip()})",
                surname=surname,
                year=year,
                page_number=page_number,
                is_secondary=is_secondary,
            )
        )
    return results


def extract_citations(pages: list[tuple[int, str]]) -> list[ExtractedCitation]:
    """Pure extraction over (page_number, text) pairs, bibliography excluded."""
    pages_lines = _normalize_pages(pages)
    heading = _find_heading(pages_lines)

    results: list[ExtractedCitation] = []
    for pi, (page_number, lines) in enumerate(pages_lines):
        if heading is not None and pi == heading[0]:
            lines = lines[: heading[1]]  # only text before the heading line
        elif heading is not None and pi > heading[0]:
            continue  # bibliography pages fully excluded
        text = " ".join(lines)

        for paren in _PAREN_RE.finditer(text):
            results.extend(_parse_parenthetical(paren.group(1), page_number))

        for narr in _NARRATIVE_RE.finditer(text):
            surname = _first_surname(narr.group(1))
            if surname:
                results.append(
                    ExtractedCitation(
                        cited_text=narr.group(0),
                        surname=surname,
                        year=int(narr.group(2)),
                        page_number=page_number,
                    )
                )
    return results


def _reference_surname(reference: models.Reference) -> str | None:
    if not reference.authors:
        return None
    # Stored author text may predate extraction repair; repair on read
    # so matching works for previously ingested documents too.
    from aip.documents.extractor import repair_reference_text

    repaired = repair_reference_text(reference.authors) or reference.authors
    first = _first_surname(repaired.split(";")[0])
    return first


def match_citation(
    citation: ExtractedCitation, references: list[models.Reference]
) -> tuple[str, models.Reference | None, list[tuple[models.Reference, float]]]:
    """Return (status, matched_reference, candidates with scores).

    Certain match requires surname AND year. Surname-only candidates
    are returned as uncertain candidates, never as certain matches.
    """
    if citation.surname is None or citation.year is None:
        return models.MatchStatus.UNMATCHED.value, None, []

    target = _fold(citation.surname)
    exact: list[models.Reference] = []
    surname_only: list[models.Reference] = []
    for ref in references:
        if ref.review_status == models.ReviewStatus.EXCLUDED.value:
            continue
        surname = _reference_surname(ref)
        if surname is None or _fold(surname) != target:
            continue
        if ref.year == citation.year:
            exact.append(ref)
        else:
            surname_only.append(ref)

    if len(exact) == 1:
        return models.MatchStatus.MATCHED.value, exact[0], [(exact[0], 1.0)]
    if len(exact) > 1:
        return (
            models.MatchStatus.UNCERTAIN.value,
            None,
            [(ref, 0.9) for ref in exact],
        )
    if surname_only:
        return (
            models.MatchStatus.UNCERTAIN.value,
            None,
            [(ref, 0.5) for ref in surname_only],
        )
    return models.MatchStatus.UNMATCHED.value, None, []


def persist_citations(session: Session, document_id: int) -> int:
    """Extract + match + persist citations for a document (idempotent).

    Identity: (cited_text, page_number). Manually verified/rejected
    rows are never overwritten; candidate rows accumulate as history
    (duplicates by (citation, reference, method) are avoided).
    Returns number of newly inserted citation rows.
    """
    from aip.documents.extractor import repair_extracted_text

    pages = [
        (p.page_number, repair_extracted_text(p.extracted_text or ""))
        for p in session.scalars(
            select(models.DocumentPage)
            .where(models.DocumentPage.document_id == document_id)
            .order_by(models.DocumentPage.page_number)
        ).all()
    ]
    references = session.scalars(
        select(models.Reference).where(models.Reference.document_id == document_id)
    ).all()
    extracted = extract_citations(pages)
    # Eager-load candidates to avoid lazy-load queries per citation (N+1).
    existing_citations = session.scalars(
        select(models.Citation)
        .where(models.Citation.document_id == document_id)
    ).all()
    for _c in existing_citations:
        _ = _c.candidates  # populate relationship in one pass
    # Identity keys must use REPAIRED text: rows stored before glyph
    # repair hold damaged cited_text and would never match a fresh
    # extraction, duplicating citations on every rerun.
    existing = {
        (repair_extracted_text(c.cited_text or ""), c.page_number): c
        for c in existing_citations
    }

    inserted = 0
    for item in extracted:
        row = existing.get(item.identity_key)
        status, matched, candidates = match_citation(item, references)
        if row is None:
            row = models.Citation(
                document_id=document_id,
                cited_text=item.cited_text,
                page_number=item.page_number,
                match_status=status,
                match_method="author_year" if status != models.MatchStatus.UNMATCHED.value else None,
                match_confidence=candidates[0][1] if candidates else None,
            )
            session.add(row)
            session.flush()
            existing[item.identity_key] = row
            inserted += 1
        elif row.match_status in (
            models.MatchStatus.MANUALLY_VERIFIED.value,
            models.MatchStatus.MANUALLY_REJECTED.value,
        ):
            # Decision stays untouched; only migrate the stored text to
            # its repaired identity so future runs keep matching this row.
            row.cited_text = item.cited_text
            continue
        else:
            row.cited_text = item.cited_text  # migrate damaged -> repaired
            row.match_status = status
            row.match_method = "author_year" if status != models.MatchStatus.UNMATCHED.value else None
            row.match_confidence = candidates[0][1] if candidates else None

        if matched is not None:
            row.reference_id = matched.id
        seen = {(cand.reference_id, cand.method) for cand in row.candidates}
        for ref, score in candidates:
            key = (ref.id, "author_year")
            if key not in seen:
                session.add(
                    models.CitationMatchCandidate(
                        citation_id=row.id,
                        reference_id=ref.id,
                        score=score,
                        method="author_year",
                    )
                )
                seen.add(key)
    session.flush()
    return inserted


def extract_and_persist(session: Session, document_id: int) -> int:
    inserted = persist_citations(session, document_id)
    session.commit()
    return inserted


def manual_verify(session: Session, citation_id: int, reference_id: int) -> models.Citation:
    """User picks a candidate (or any reference): record the decision,
    keep the automatic candidate history intact."""
    citation = session.get(models.Citation, citation_id)
    if citation is None:
        raise ValueError("Citation not found")
    citation.reference_id = reference_id
    citation.match_status = models.MatchStatus.MANUALLY_VERIFIED.value
    citation.match_method = "manual"
    citation.match_confidence = 1.0
    from datetime import datetime, timezone

    citation.reviewed_at = datetime.now(timezone.utc)
    session.flush()
    return citation


def manual_reject(session: Session, citation_id: int) -> models.Citation:
    citation = session.get(models.Citation, citation_id)
    if citation is None:
        raise ValueError("Citation not found")
    citation.reference_id = None
    citation.match_status = models.MatchStatus.MANUALLY_REJECTED.value
    citation.match_method = "manual"
    from datetime import datetime, timezone

    citation.reviewed_at = datetime.now(timezone.utc)
    session.flush()
    return citation
