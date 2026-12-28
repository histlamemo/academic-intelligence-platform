"""Shared DOI normalization and extraction service.

Used by Stage 3 (document-wide DOI listing) and Stage 4 (reference
parsing / citation verification). Normalization lives in exactly one
place so every caller agrees on identity.
"""

from __future__ import annotations

import re

# DOI pattern: 10.<4-9 digit registrant>/<suffix without whitespace or
# quotes/brackets/markup>. Suffix end punctuation is trimmed afterwards.
_DOI_RE = re.compile(r"10\.\d{4,9}/[^\s\"'<>\[\]{}()]+")
_DOI_PREFIXES = (
    "https://doi.org/",
    "http://doi.org/",
    "https://dx.doi.org/",
    "http://dx.doi.org/",
    "doi.org/",
    "dx.doi.org/",
    "doi:",
)
_TRAILING_JUNK = ".,;:)"


def normalize_doi(value: str | None) -> str | None:
    """Normalize a DOI string; return None if it is not a plausible DOI."""
    if not value:
        return None
    text = value.strip().strip("\"'<>()[]{}")
    lowered = text.lower()
    for prefix in _DOI_PREFIXES:
        if lowered.startswith(prefix):
            text = text[len(prefix):]
            lowered = text.lower()
            break
    text = text.strip().rstrip(_TRAILING_JUNK).lower()
    if _DOI_RE.fullmatch(text):
        return text
    return None


def extract_dois(text: str) -> list[str]:
    """Extract normalized DOIs from text, preserving order and duplicates."""
    if not text:
        return []
    found: list[str] = []
    for match in _DOI_RE.finditer(text):
        normalized = normalize_doi(match.group(0))
        if normalized:
            found.append(normalized)
    return found


def unique_dois(text: str) -> list[str]:
    """Extract DOIs, de-duplicated while preserving first-seen order."""
    seen: set[str] = set()
    result: list[str] = []
    for doi in extract_dois(text):
        if doi not in seen:
            seen.add(doi)
            result.append(doi)
    return result
