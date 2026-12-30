"""Document intelligence: academic structure analysis (Milestone 4).

Pure functions over extracted page texts — no DB, no Streamlit, no LLM.
Input mirrors extractor.PageText objects (page_number, text, ...) plus
optional PDF metadata. Output is a DocumentStructure describing
detected sections (TR/EN headings), hierarchy (numbered subsections
stay nested), document type, and deterministic heuristic confidence.

Confidence semantics: heuristic indicators in [0, 1] derived from
signal strength (exact known heading > numbered form > font/uppercase
signals). They are NOT statistically calibrated probabilities.

Conservatism rules:
* Numbered headings (1., 1.1, 2.1) nest by depth — a subsection is
  never promoted to a top-level section.
* When reading order looks unreliable (very short lines mixed with
  interleaved columns), section *content* is still attached per page
  range, but confidence drops and boundary claims stay minimal.
* Unknown/ambiguous structures yield type "unknown" and few/no
  sections rather than forced classifications.
* Missing expected sections are informational only — findings are
  never fed into risk scoring.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from enum import Enum


class SectionKind(str, Enum):
    ABSTRACT = "abstract"
    INTRODUCTION = "introduction"
    LITERATURE_REVIEW = "literature_review"
    METHODOLOGY = "methodology"
    RESULTS = "results"
    DISCUSSION = "discussion"
    CONCLUSION = "conclusion"
    REFERENCES = "references"
    OTHER = "other"


class DocumentType(str, Enum):
    JOURNAL_ARTICLE = "journal_article"
    THESIS = "thesis"
    CONFERENCE_PAPER = "conference_paper"
    RESEARCH_REPORT = "research_report"
    BOOK_CHAPTER = "book_chapter"
    UNKNOWN = "unknown"


@dataclass
class DetectedSection:
    kind: SectionKind
    title: str
    start_page: int
    end_page: int
    content: str
    confidence: float
    children: list[DetectedSection] = field(default_factory=list)
    parent_number: str | None = None  # e.g. "1" for section 1.1


@dataclass
class DocumentStructure:
    document_type: DocumentType
    type_confidence: float
    sections: list[DetectedSection]
    missing_expected: list[SectionKind]
    language: str  # "tr" | "en" | "unknown"


# Canonical heading aliases (TR + EN), matched after normalization.
_ALIASES: dict[SectionKind, set[str]] = {
    SectionKind.ABSTRACT: {"abstract", "özet", "ozet"},
    SectionKind.INTRODUCTION: {"introduction", "giriş", "giris"},
    SectionKind.LITERATURE_REVIEW: {
        "literature review", "literatür taraması", "literatur taramasi",
        "literatür", "related work",
    },
    SectionKind.METHODOLOGY: {
        "methodology", "methods", "method", "yöntem", "yontem",
        "araştırma yöntemi", "arastirma yontemi",
    },
    SectionKind.RESULTS: {"results", "findings", "bulgular", "sonuçlar", "sonuclar"},
    SectionKind.DISCUSSION: {"discussion", "tartışma", "tartisma"},
    SectionKind.CONCLUSION: {
        "conclusion", "conclusions", "sonuç", "sonuc",
    },
    SectionKind.REFERENCES: {
        "references", "bibliography", "kaynakça", "kaynakca", "kaynaklar",
    },
}

# Expected sections per document type (informational only).
_EXPECTED: dict[DocumentType, list[SectionKind]] = {
    DocumentType.JOURNAL_ARTICLE: [
        SectionKind.ABSTRACT, SectionKind.INTRODUCTION,
        SectionKind.METHODOLOGY, SectionKind.RESULTS,
        SectionKind.DISCUSSION, SectionKind.CONCLUSION,
        SectionKind.REFERENCES,
    ],
    DocumentType.THESIS: [
        SectionKind.ABSTRACT, SectionKind.INTRODUCTION,
        SectionKind.LITERATURE_REVIEW, SectionKind.METHODOLOGY,
        SectionKind.RESULTS, SectionKind.CONCLUSION, SectionKind.REFERENCES,
    ],
    DocumentType.CONFERENCE_PAPER: [
        SectionKind.ABSTRACT, SectionKind.INTRODUCTION,
        SectionKind.RESULTS, SectionKind.CONCLUSION, SectionKind.REFERENCES,
    ],
    DocumentType.RESEARCH_REPORT: [
        SectionKind.INTRODUCTION, SectionKind.RESULTS,
        SectionKind.CONCLUSION, SectionKind.REFERENCES,
    ],
    DocumentType.BOOK_CHAPTER: [
        SectionKind.INTRODUCTION, SectionKind.CONCLUSION,
        SectionKind.REFERENCES,
    ],
    DocumentType.UNKNOWN: [],
}

_NUMBERED_RE = re.compile(r"^\s*(\d+(?:\.\d+)*)\.?\s+(\S.*)$")
_TURKISH_HINT_RE = re.compile(
    r"\b(ve|kaynakça|atıf|yıl|yayın|dergi|üniversitesi|tez|giriş|yöntem|bulgular)\b",
    re.IGNORECASE,
)


def _fold(value: str) -> str:
    lowered = value.casefold()
    # NFKD does not decompose dotless ı (U+0131); map it explicitly so
    # Turkish headings fold onto their ASCII aliases ("tartışma" ->
    # "tartisma"). İ (U+0130) casefolds to i + combining dot, handled below.
    lowered = lowered.replace("ı", "i")
    decomposed = unicodedata.normalize("NFKD", lowered)
    base = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(base.split())


def _match_kind(title_text: str) -> tuple[SectionKind | None, str | None, float]:
    """Match a candidate heading line.

    Returns (kind, number_prefix, base_confidence). Numbered forms
    (e.g. '1.2 Yöntem') carry their number for hierarchy decisions.
    """
    text = title_text.strip().rstrip(":")
    number: str | None = None
    rest = text
    numbered = _NUMBERED_RE.match(text)
    if numbered and len(numbered.group(2)) >= 3:
        number = numbered.group(1)
        rest = numbered.group(2).strip()
    folded = _fold(rest)
    for kind, aliases in _ALIASES.items():
        if folded in aliases:
            conf = 0.9 if number is None else 0.85
            return kind, number, conf
    # Prefix match for variants like '1. Introduction and Background'
    for kind, aliases in _ALIASES.items():
        for alias in aliases:
            if folded.startswith(alias + " ") and len(folded) <= len(alias) + 30:
                return kind, number, 0.7 if number is None else 0.65
    return None, number, 0.0


def _is_uppercase_heading(line: str) -> bool:
    text = line.strip()
    if not (4 <= len(text) <= 80):
        return False
    letters = [c for c in text if c.isalpha()]
    if len(letters) < 4:
        return False
    return sum(1 for c in letters if c.isupper()) >= 0.85 * len(letters)


def _is_plausible_numbered_heading(line: str, number: str) -> bool:
    """Numbered heading must look like a heading, not body prose.

    Rejects: lines starting with a bare number without a dot
    ("3 alt boyut..."), lines containing '=' or ';' statistics junk,
    e-mail addresses, and lines longer than a heading.
    """
    text = line.strip()
    if not text or len(text) > 80:
        return False
    if "@" in text or "=" in text or ";" in text:
        return False
    # A numbered heading must use the dotted form ("1. ...", "1.1 ...").
    # A bare leading number with no dot is body prose in the overwhelming
    # majority of cases ("3 alt boyut, 31 madde", "2 Prof. Dr., ...").
    if "," in text:
        return False
    m = re.match(r"^(\d+(?:\.\d+)*)\.?\s+(\S.*)$", text)
    if not m:
        return False
    # Remaining title: mostly letters/spaces, at least 2 words or a
    # known alias word; reject digit-heavy fragments ("ile .94").
    rest = m.group(2)
    letters = [c for c in rest if c.isalpha()]
    if len(letters) < 4:
        return False
    digits = sum(1 for c in rest if c.isdigit())
    return digits <= max(2, len(rest) // 4)


def _is_plausible_uppercase_heading(line: str) -> bool:
    """Uppercase signal alone is weak: additionally require alphabetic
    dominance (rejects e-mail lines, affiliations, statistic dumps)."""
    text = line.strip()
    if "@" in text or "=" in text:
        return False
    if not _is_uppercase_heading(text):
        return False
    alpha = sum(1 for c in text if c.isalpha())
    return alpha >= 0.6 * len(text.replace(" ", ""))


def _depth(number: str | None) -> int:
    if not number:
        return 1
    return number.count(".") + 1


@dataclass
class _RawHeading:
    kind: SectionKind
    title: str
    page_number: int
    line_index: int  # within page, for content slicing
    number: str | None
    confidence: float


def _page_text(page) -> str:
    """Text of a page-like object, glyph-repaired on read.

    extractor.PageText uses `text`; persisted DocumentPage rows use
    `extracted_text` (which may predate the repair at extraction).
    Applying repair here fixes previously ingested documents in place.
    """
    from aip.documents.extractor import repair_extracted_text

    raw = getattr(page, "text", None) or getattr(page, "extracted_text", "") or ""
    return repair_extracted_text(raw)


def _collect_headings(pages) -> list[_RawHeading]:
    headings: list[_RawHeading] = []
    for page in pages:
        lines = _page_text(page).splitlines()
        for idx, line in enumerate(lines):
            stripped = line.strip()
            if not stripped or len(stripped) > 120:
                continue
            kind, number, conf = _match_kind(stripped)
            if kind is not None:
                headings.append(
                    _RawHeading(kind, stripped, page.page_number, idx, number, conf)
                )
            elif number is not None and _is_plausible_numbered_heading(stripped, number):
                # Numbered but unrecognized heading (e.g. "1.1 Background"):
                # keep it as OTHER so hierarchy nesting works. Guarded by
                # _is_plausible_numbered_heading so body lines that merely
                # start with a number ("3 alt boyut, 31 madde",
                # "1, Ramazan") are NOT promoted to sections (owner UAT).
                headings.append(
                    _RawHeading(
                        SectionKind.OTHER, stripped, page.page_number, idx,
                        number, 0.5,
                    )
                )
            elif _is_plausible_uppercase_heading(stripped):
                headings.append(
                    _RawHeading(
                        SectionKind.OTHER, stripped, page.page_number, idx,
                        number, 0.4,
                    )
                )
    return headings


def _slice_content(pages_by_number, start_page, start_line, end_page, end_line) -> str:
    parts: list[str] = []
    for pn in range(start_page, end_page + 1):
        lines = pages_by_number.get(pn, "").splitlines()
        lo = start_line + 1 if pn == start_page else 0
        hi = end_line if pn == end_page else len(lines)
        chunk = "\n".join(lines[lo:hi]).strip()
        if chunk:
            parts.append(chunk)
    return "\n".join(parts)


def _build_sections(pages, raw_headings: list[_RawHeading]) -> list[DetectedSection]:
    pages_by_number = {p.page_number: _page_text(p) for p in pages}
    ordered_pages = sorted(pages_by_number)
    if not ordered_pages or not raw_headings:
        return []

    sections: list[DetectedSection] = []
    stack: list[DetectedSection] = []  # current open sections by depth

    for i, raw in enumerate(raw_headings):
        nxt = raw_headings[i + 1] if i + 1 < len(raw_headings) else None
        end_page = nxt.page_number if nxt else ordered_pages[-1]
        end_line = nxt.line_index if nxt else len(pages_by_number.get(end_page, "").splitlines())
        # If the next heading is a child of this one, content still runs
        # to the next heading line (exclusive) — standard slicing.
        content = _slice_content(
            pages_by_number, raw.page_number, raw.line_index, end_page, end_line
        )
        section = DetectedSection(
            kind=raw.kind,
            title=raw.title,
            start_page=raw.page_number,
            end_page=end_page,
            content=content,
            confidence=raw.confidence,
            parent_number=raw.number.split(".")[0] if raw.number and "." in raw.number else None,
        )
        section._number = raw.number  # nesting key (depth + parent match)

        depth = _depth(raw.number)
        # Pop deeper-or-equal open sections; attach to remaining top.
        while stack and _depth_of(stack[-1]) >= depth:
            stack.pop()
        if stack:
            stack[-1].children.append(section)
        else:
            sections.append(section)
        stack.append(section)
    return sections


def _depth_of(section: DetectedSection) -> int:
    number = getattr(section, "_number", None)
    return _depth(number)


def _flatten(sections: list[DetectedSection]) -> list[DetectedSection]:
    out: list[DetectedSection] = []
    for s in sections:
        out.append(s)
        out.extend(_flatten(s.children))
    return out


def _classify_type(all_text: str, metadata_title: str | None,
                   metadata_author: str | None, sections: list[DetectedSection],
                   page_count: int) -> tuple[DocumentType, float]:
    lowered = all_text.lower()
    kinds = {s.kind for s in _flatten(sections)}
    scores: dict[DocumentType, float] = {t: 0.0 for t in DocumentType}

    if "üniversitesi" in lowered or "university" in lowered or "enstitü" in lowered or "institute" in lowered:
        scores[DocumentType.THESIS] += 2.0
    if "yüksek lisans" in lowered or "doktora" in lowered or "doctoral" in lowered or "master" in lowered:
        scores[DocumentType.THESIS] += 1.5
    if page_count >= 40:
        scores[DocumentType.THESIS] += 0.5

    if "proceedings" in lowered or "conference" in lowered or "bildiri" in lowered:
        scores[DocumentType.CONFERENCE_PAPER] += 2.0

    if "rapor" in lowered or "report" in lowered or "teknik rapor" in lowered:
        scores[DocumentType.RESEARCH_REPORT] += 1.0

    if "editör" in lowered or "editor" in lowered or "bölüm:" in lowered:
        scores[DocumentType.BOOK_CHAPTER] += 1.0

    journal_signals = 0
    if SectionKind.ABSTRACT in kinds:
        journal_signals += 1
    if SectionKind.REFERENCES in kinds:
        journal_signals += 1
    if metadata_title or metadata_author:
        journal_signals += 1
    if re.search(r"\b\d+\(\d+\),\s*\d+[-–]\d+", all_text):  # volume(issue), pages
        journal_signals += 1
    scores[DocumentType.JOURNAL_ARTICLE] += journal_signals * 0.8

    best = max(scores, key=lambda t: scores[t])
    if scores[best] < 1.0:
        return DocumentType.UNKNOWN, 0.3
    conf = min(0.95, max(0.5, scores[best] / (scores[best] + 1.5)))
    return best, round(conf, 3)


def analyze_structure(pages, metadata_title: str | None = None,
                      metadata_author: str | None = None) -> DocumentStructure:
    """Analyze already-extracted pages into a DocumentStructure.

    `pages` items need page_number and either `text` (extractor.PageText)
    or `extracted_text` (persisted DocumentPage rows) — both accepted.
    """
    pages = sorted(pages, key=lambda p: p.page_number)
    all_text = "\n".join(_page_text(p) for p in pages)
    language = "tr" if _TURKISH_HINT_RE.search(all_text) else ("en" if all_text.strip() else "unknown")

    raw_headings = _collect_headings(pages)
    # Deduplicate repeated identical headings on the same page (running
    # headers/footers): keep the first occurrence.
    seen: set[tuple[str, int]] = set()
    unique: list[_RawHeading] = []
    for h in raw_headings:
        key = (_fold(h.title), h.page_number)
        if key in seen:
            continue
        seen.add(key)
        unique.append(h)

    sections = _build_sections(pages, unique)
    doc_type, type_conf = _classify_type(
        all_text, metadata_title, metadata_author, sections, len(pages)
    )

    present = {s.kind for s in _flatten(sections)}
    expected = _EXPECTED.get(doc_type, [])
    missing = [k for k in expected if k not in present]

    return DocumentStructure(
        document_type=doc_type,
        type_confidence=type_conf,
        sections=sections,
        missing_expected=missing,
        language=language,
    )
