"""Bibliography extraction from per-page document text (Stage 4, Step 1).

Deterministic rules only (no LLM):
* Locate the bibliography section by heading
  (References / Bibliography / Kaynakça), or fall back to the longest
  run of year-pattern entries.
* Split entries at APA year patterns: "(YYYY)" / "(y.y.)" / "(t.y.)" —
  a meta-supported entry start is the author text before the year.
* Extract authors / year / title / DOI from each entry.
* parse_confidence: fraction of entry fields successfully extracted,
  capped at 0.5 when the bibliography heading was not found.
* Every entry records page_number (start page) for evidence traceability.

Persistence rule (mandatory): rows marked manually_corrected or
excluded are NEVER overwritten by automatic extraction. Re-running
extraction only inserts entries for a document that has none yet, or
updates rows still in auto_extracted/uncertain state when their raw
text matches exactly.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from aip import models
from aip.doi import normalize_doi

_HEADINGS = {
    "references",
    "bibliography",
    "kaynakça",
    "kaynakca",
    "kaynaklar",
}
_YEAR_RE = re.compile(r"\(((?:19|20)\d\d|y\.y\.|t\.y\.|n\.d\.)\)")
# Bare-year entry start (APA violation, but still a real entry boundary):
# "Doe, J. 2020. Title..." — surname/initials, space, year, period.
_BARE_YEAR_START_RE = re.compile(
    r"^(?P<authors>.{3,80}?)\s+(?P<year>(?:19|20)\d\d)\.\s+(?P<rest>[A-ZÇĞİÖŞÜ])"
)
_BARE_YEAR_ANY_RE = re.compile(r"\s((?:19|20)\d\d)\.\s+[A-ZÇĞİÖŞÜ]")
# Entry start: start-of-text, or the text right after ". " before an
# author block followed by a year parenthesis (handled by splitting).
_TITLE_END_RE = re.compile(r"\.\s+")
_DOI_URL_RE = re.compile(r"https?://doi\.org/\S+|doi:\s*\S+", re.IGNORECASE)


@dataclass
class ExtractedReference:
    raw_text: str
    authors: str | None
    year: int | None
    title: str | None
    doi_normalized: str | None
    parse_confidence: float
    page_number: int | None
    has_heading: bool


def _normalize_pages(pages: list[tuple[int, str]]) -> list[tuple[int, list[str]]]:
    """Return (page_number, lines) with lines stripped of empties."""
    result = []
    for number, text in pages:
        lines = [ln.strip() for ln in (text or "").splitlines()]
        result.append((number, lines))
    return result


def _find_heading(pages_lines: list[tuple[int, list[str]]]) -> tuple[int, int] | None:
    """Return (page index, line index) of the bibliography heading."""
    for pi, (_num, lines) in enumerate(pages_lines):
        for li, line in enumerate(lines):
            cleaned = line.strip().rstrip(":").lower()
            if cleaned in _HEADINGS:
                return pi, li
    return None


def _join_entry(lines: list[str]) -> str:
    return " ".join(ln for ln in lines if ln.strip()).strip()


def _split_entries(pages_lines, start_pi, start_li):
    """Yield (page_number, entry_text) for each entry in the bibliography."""
    entries: list[tuple[int, str]] = []
    current: list[str] = []
    current_page: int | None = None

    def flush():
        if current:
            text = _join_entry(current)
            if text:
                entries.append((current_page, text))

    for pi in range(start_pi, len(pages_lines)):
        page_number, lines = pages_lines[pi]
        line_range = range(start_li + 1, len(lines)) if pi == start_pi else range(len(lines))
        for li in line_range:
            line = lines[li]
            if _looks_like_entry_start(line, current) or _looks_like_bare_year_start(line, current):
                flush()
                current = [line]
                current_page = page_number
            else:
                if not current:
                    current_page = page_number
                current.append(line)
    flush()
    return entries


_APA_AUTHOR_START_RE = re.compile(r"^[A-ZÇĞİÖŞÜ][\wÇĞİÖŞÜçğıöşü'’.-]*\s*,\s*[A-ZÇĞİÖŞÜ]\.")


def _looks_like_entry_start(line: str, current: list[str]) -> bool:
    """Heuristic: a year parenthesis near the start of the line starts
    a new entry when the previous entry is non-empty. First entry of
    the bibliography always starts a new entry."""
    if not current:
        return True
    match = _YEAR_RE.search(line)
    if not match:
        return False
    # Year should occur within roughly the first 120 characters
    # (author block precedes it in APA format).
    return match.start() <= 120


def _looks_like_apa_entry_start(line: str) -> bool:
    """Strong bibliography-entry signal: 'Surname, I.' at line start.

    Required in the no-heading fallback so body prose that merely
    contains an in-text citation like '(Smith, 2020)' is not turned
    into a fabricated reference (found by e2e scenario 2).
    """
    return bool(_APA_AUTHOR_START_RE.match(line))


def _looks_like_bare_year_start(line: str, current: list[str]) -> bool:
    """A line beginning 'Surname, I. YYYY. Title' starts a new entry even
    without parentheses (bare year). Without this, non-parenthesized
    entries get glued onto the following entry and vanish from APA audit."""
    if not current:
        return True
    return bool(_BARE_YEAR_START_RE.match(line)) or bool(_BARE_YEAR_ANY_RE.search(line))


def _extract_fields(raw: str):
    authors = None
    year = None
    title = None
    doi = None

    year_match = _YEAR_RE.search(raw)
    if year_match is None:
        bare = _BARE_YEAR_START_RE.match(raw)
        if bare:
            authors = bare.group("authors").rstrip(" .").strip() or None
            year = int(bare.group("year"))
            rest = raw[bare.end():].lstrip(" .")
            title_match = _TITLE_END_RE.search(rest)
            title = (rest[: title_match.start()].strip() or None) if title_match else (rest.strip() or None)
            doi_match = _DOI_URL_RE.search(raw)
            doi = normalize_doi(doi_match.group(0)) if doi_match else None
            if doi is None:
                from aip.doi import extract_dois
                found = extract_dois(raw)
                doi = found[0] if found else None
            return authors, year, title, doi
    if year_match:
        authors = raw[: year_match.start()].rstrip(" .").strip() or None
        year_text = year_match.group(1)
        if year_text.isdigit():
            year = int(year_text)
        rest = raw[year_match.end():].lstrip(" .")
        title_match = _TITLE_END_RE.search(rest)
        if title_match:
            title = rest[: title_match.start()].strip() or None
        else:
            title = rest.strip() or None

    doi_match = _DOI_URL_RE.search(raw)
    if doi_match:
        doi = normalize_doi(doi_match.group(0))
    if doi is None:
        from aip.doi import extract_dois

        found = extract_dois(raw)
        doi = found[0] if found else None

    return authors, year, title, doi


def _confidence(authors, year, title, doi, has_heading) -> float:
    fields = [authors is not None, year is not None, title is not None, doi is not None]
    score = sum(fields) / len(fields)
    if has_heading:
        return round(score, 3)
    return round(min(score, 0.5), 3)


def extract_references(pages: list[tuple[int, str]]) -> list[ExtractedReference]:
    """Pure extraction over (page_number, text) pairs. No DB access."""
    pages_lines = _normalize_pages(pages)
    heading = _find_heading(pages_lines)
    if heading is not None:
        start_pi, start_li = heading
        has_heading = True
    else:
        # Fallback: treat whole document as candidate text at low confidence.
        start_pi, start_li = 0, -1
        has_heading = False

    raw_entries = _split_entries(pages_lines, start_pi, start_li)
    results: list[ExtractedReference] = []
    for page_number, raw in raw_entries:
        if len(raw) < 10:  # fragment, not a real entry
            continue
        if not has_heading and not _looks_like_apa_entry_start(raw):
            # No-heading fallback: body prose is not a bibliography.
            # Only genuine APA-shaped entries are kept (low confidence).
            continue
        authors, year, title, doi = _extract_fields(raw)
        results.append(
            ExtractedReference(
                raw_text=raw,
                authors=authors,
                year=year,
                title=title,
                doi_normalized=doi,
                parse_confidence=_confidence(authors, year, title, doi, has_heading),
                page_number=page_number,
                has_heading=has_heading,
            )
        )
    return results


def persist_references(session: Session, document_id: int, extracted: list[ExtractedReference]) -> int:
    """Insert extracted references for a document.

    Mandatory protection: existing rows in manually_corrected or
    excluded state are never overwritten, and rows are only updated
    when still auto_extracted/uncertain AND raw text matches exactly.
    Returns number of rows inserted.
    """
    existing = session.scalars(
        select(models.Reference).where(models.Reference.document_id == document_id)
    ).all()
    protected = {
        r.original_extracted_text
        for r in existing
        if r.review_status in ("manually_corrected", "excluded", "manually_confirmed")
    }
    by_original = {r.original_extracted_text: r for r in existing}

    inserted = 0
    for entry in extracted:
        if entry.raw_text in protected:
            continue  # user-owned: never touch
        row = by_original.get(entry.raw_text)
        if row is not None:
            if row.review_status in ("auto_extracted", "uncertain"):
                row.authors = entry.authors
                row.year = entry.year
                row.title = entry.title
                row.doi_normalized = entry.doi_normalized
                row.parse_confidence = entry.parse_confidence
                row.page_number = entry.page_number
            continue
        session.add(
            models.Reference(
                document_id=document_id,
                raw_text=entry.raw_text,
                original_extracted_text=entry.raw_text,
                authors=entry.authors,
                year=entry.year,
                title=entry.title,
                doi_normalized=entry.doi_normalized,
                parse_confidence=entry.parse_confidence,
                page_number=entry.page_number,
                review_status=(
                    models.ReviewStatus.AUTO_EXTRACTED.value
                    if entry.has_heading
                    else models.ReviewStatus.UNCERTAIN.value
                ),
            )
        )
        inserted += 1
    session.flush()
    return inserted


def extract_and_persist(session: Session, document_id: int) -> list[ExtractedReference]:
    """Load document pages, extract, persist (respecting manual protection)."""
    from aip.documents.extractor import repair_extracted_text

    pages = [
        (p.page_number, repair_extracted_text(p.extracted_text or ""))
        for p in session.scalars(
            select(models.DocumentPage)
            .where(models.DocumentPage.document_id == document_id)
            .order_by(models.DocumentPage.page_number)
        ).all()
    ]
    extracted = extract_references(pages)
    persist_references(session, document_id, extracted)
    session.commit()
    return extracted
