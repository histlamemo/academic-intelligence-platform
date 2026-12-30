"""PyMuPDF text extraction with safety limits and scanned-PDF detection.

Pure functions over bytes: no database, no UI. The ingest layer persists
the result. Limits are module constants so Stage 4 can share them.

Rules (approved):
* Encrypted PDFs are rejected before extraction.
* Scanned/image-only PDFs (>= SCANNED_EMPTY_RATIO of pages with fewer
  than MIN_CHARS_PER_TEXT_PAGE characters) are detected as such;
  OCR is NOT supported in Alpha.
* A page exceeding MAX_PAGE_CHARS is SKIPPED and recorded in
  skipped_pages — never silently treated as an empty page.
* Total extracted text is capped at MAX_TOTAL_CHARS (5,000,000 chars).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import fitz  # PyMuPDF

MAX_FILE_BYTES = 50 * 1024 * 1024          # 50 MB upload limit
MAX_PAGES = 500
MAX_TOTAL_CHARS = 5_000_000                # len(text) total, explicit
MAX_PAGE_CHARS = 200_000                   # per-page ceiling; exceed -> skip+report
MIN_CHARS_PER_TEXT_PAGE = 20               # below this a page counts as "empty"
SCANNED_EMPTY_RATIO = 0.90                 # >=90% empty pages -> scanned


class PdfExtractionError(Exception):
    """Raised for unreadable/encrypted/oversized inputs (message is safe)."""


@dataclass
class PageText:
    page_number: int
    text: str
    character_count: int
    skipped: bool = False


@dataclass
class HeadingCandidate:
    text: str
    page_number: int
    level: int  # 1 = document title candidate, 2 = section heading


@dataclass
class ExtractionResult:
    page_count: int
    pages: list[PageText]
    status: str  # "ready" | "scanned_or_image_only" | "failed"
    skipped_pages: list[int] = field(default_factory=list)
    total_chars: int = 0
    text_truncated: bool = False
    metadata_title: str | None = None
    metadata_author: str | None = None
    headings: list[HeadingCandidate] = field(default_factory=list)


def validate_upload(data: bytes) -> None:
    """Upload guards: size + real PDF signature + parseability.

    Raises PdfExtractionError with a user-safe Turkish message.
    """
    if not data:
        raise PdfExtractionError("Dosya boş görünüyor.")
    if len(data) > MAX_FILE_BYTES:
        raise PdfExtractionError("Dosya çok büyük (en fazla 50 MB).")
    # Signature must be %PDF-<digit>.<digit> (e.g. %PDF-1.7); a bare
    # "%PDF-" prefix on arbitrary bytes is not sufficient.
    header = data[:8]
    if len(header) < 8 or header[:5] != b"%PDF-" or not (
        header[5:6].isdigit() and header[6:7] == b"." and header[7:8].isdigit()
    ):
        raise PdfExtractionError("Bu dosya bir PDF gibi görünmüyor.")
    # And it must actually parse as a PDF (catches forged headers).
    try:
        probe = fitz.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise PdfExtractionError("Bu dosya bir PDF gibi görünmüyor.") from exc
    try:
        _ = probe.page_count
    except Exception as exc:
        raise PdfExtractionError("Bu dosya bir PDF gibi görünmüyor.") from exc
    finally:
        probe.close()


# Known section headings (conservative signals, same vocabulary as audit)
_KNOWN_HEADINGS = {
    "references", "bibliography", "kaynakça", "kaynakca", "kaynaklar",
    "abstract", "özet", "introduction", "giriş", "conclusion", "sonuç",
    "method", "methodology", "yöntem", "results", "bulgular", "discussion",
    "tartışma", "acknowledgements", "teşekkür",
}


# Glyph-substitution damage in journal PDFs (Critical Bug Fix).
#
# Root cause: the PDF's embedded fonts ship with broken/missing
# ToUnicode CMaps, so PyMuPDF maps glyphs to look-alike codepoints from
# other scripts. The damage is at glyph level, before any of our code
# runs; NFC/NFKC normalization cannot fix it (these are distinct,
# valid codepoints, just wrong ones). Repair therefore happens HERE,
# at extraction, and again on read for previously stored text.
#
# Documented substitutions (verified against UAT papers). Each maps a
# damaged codepoint to the Latin letter it replaces *in Latin-word
# context*; see repair_extracted_text for the context guards.
#
#   U+0D34 ൴ MALAYALAM LETTER CHILLU K     -> i (in Latin words) / ı fallback
#   U+09FB ৻  BENGALI SIGN                 -> i (in Latin words) / ı fallback
#   U+6+U+0330 6 + COMBINING TILDE         -> i
#   U+0282 ʂ  LATIN SMALL LETTER S WITH HOOK -> s
#   U+0192 ƒ  LATIN SMALL LETTER F WITH HOOK -> f
#   U+02BC ʼ  MODIFIER LETTER APOSTROPHE   -> i
#   U+00B4 ´  ACUTE ACCENT                 -> i
#   U+2240 ≀  WREATH PRODUCT               -> v (in Latin words)
#   U+2C9F ⲟ  COPTIC CAPITAL LETTER ...    -> v (in Latin words) [observed as ⲟ-like]
#
# The v-family codepoints are only replaced inside Latin words
# (letter-surrounded), never standalone — mathematical uses survive.
import re as _re
import unicodedata as _ud

_GLYPH_FIXES = str.maketrans(
    {
        "ʼ": "i",   # U+02BC damaged i
        "´": "i",   # U+00B4 damaged i
        "ʂ": "s",   # U+0282 damaged s
        "ƒ": "f",   # U+0192 damaged f
    }
)
# Ambiguous vowels: correct letter depends on context (Latin word vs
# Turkish dotless-ı position). Handled by regex passes below.
_TILDE_I_RE = _re.compile(r"6̃")
# Latin word containing a damaged vowel (൴/৻): letters on BOTH sides
# are unknown lengths; the match is the maximal Latin-letter run.
_LATIN_WORD_RE = _re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿĀ-ſ]*[൴৻][A-Za-zÀ-ÖØ-öø-ÿĀ-ſ]*")
# Damaged 'v' (≀/ⲟ): replace ONLY when letter-surrounded on both sides,
# so standalone mathematical ≀ survives (owner test case).
_DAMAGED_V_RE = _re.compile(r"(?<=[A-Za-zÀ-ÖØ-öø-ÿĀ-ſ])[≀ⲟ](?=[A-Za-zÀ-ÖØ-öø-ÿĀ-ſ])")


def repair_extracted_text(text: str) -> str:
    """Repair glyph-substitution damage in extracted text.

    Earliest stage: called on every extracted page before persistence,
    on read of stored page text, AND on already-stored Reference fields
    (raw_text/authors/title) via repair_reference_text. Idempotent.

    Context rules (conservative — no blind global replacement):
    * '6' + U+0330 -> 'i' (the two-codepoint 'i' glyph).
    * U+0D34/U+09FB inside a Latin word -> 'i'; standalone -> 'ı'
      (preserves legitimate Turkish dotless-ı contexts).
    * U+2240/U+2C9F letter-surrounded -> 'v'; standalone untouched
      (mathematical/product symbols survive).
    * U+0282 -> 's', U+0192 -> 'f', U+02BC/U+00B4 -> 'i' (unambiguous).
    Legitimate Turkish (ç ğ ı İ ö ş ü) and non-Latin text pass through
    unchanged; repair is idempotent.
    """
    if not text:
        return text
    # Normalize first so decomposed sequences compose consistently.
    text = _ud.normalize("NFC", text)
    # 1) 'i' as 6 + combining tilde.
    text = _TILDE_I_RE.sub("i", text)

    def _fix_latin_word(m: _re.Match) -> str:
        word = m.group(0)
        big = word[0].isupper() if word else False

        def repl(ch: str, idx: int) -> str:
            # Capitalize ONLY when the damaged char is the word's first
            # letter and the word is capitalized. Mid-word fixes stay
            # lowercase ("Artİficial" was the bug: big=True leaked).
            upper = big and idx == 0
            if ch in "൴৻":
                return "İ" if upper else "i"
            return "V" if upper else "v"

        out = []
        for idx, ch in enumerate(word):
            if ch in "൴৻≀ⲟ":
                out.append(repl(ch, idx))
            else:
                out.append(ch)
        return "".join(out)

    text = _LATIN_WORD_RE.sub(_fix_latin_word, text)
    # Damaged 'v': letter-surrounded only (standalone ≀ = math symbol).
    text = _DAMAGED_V_RE.sub(lambda _m: "v", text)
    text = text.translate(_GLYPH_FIXES)
    text = text.replace("൴", "ı").replace("৻", "ı")
    return text


def repair_reference_text(value: str | None) -> str | None:
    """Repair a single stored reference field (authors/title/raw).

    References persisted BEFORE the extraction-stage repair keep their
    damaged text; every read path that displays or matches them must
    pass through here so old documents render cleanly without
    re-upload. None passes through.
    """
    if value is None:
        return None
    return repair_extracted_text(value)


def _detect_headings(doc, page_count: int) -> list[HeadingCandidate]:
    """Conservative heading detection: font-size outliers on page 1
    (title candidate), plus known section headings anywhere.
    False positives are minimized by requiring either a size signal
    or an exact known-heading match; results keep page numbers."""
    headings: list[HeadingCandidate] = []
    try:
        # Title candidate: largest font spans on the first page.
        if page_count >= 1:
            data = doc[0].get_text("dict")
            spans = []
            for block in data.get("blocks", []):
                for line in block.get("lines", []):
                    for span in line.get("spans", []):
                        text = (span.get("text") or "").strip()
                        size = float(span.get("size") or 0)
                        if text and size > 0:
                            spans.append((size, text))
            if spans:
                max_size = max(s for s, _ in spans)
                body_sizes = [s for s, _ in spans if s < max_size]
                # Title stands out only if clearly larger than body text.
                if body_sizes and max_size >= max(body_sizes) * 1.4:
                    title_text = " ".join(
                        t for s, t in spans if s == max_size
                    ).strip()
                    if title_text:
                        headings.append(
                            HeadingCandidate(title_text[:200], 1, 1)
                        )
    except Exception:
        pass  # heading detection is best-effort; text extraction stands

    # Known section headings across pages.
    for index in range(page_count):
        page_number = index + 1
        text = doc[index].get_text("text") or ""
        for line in text.splitlines():
            cleaned = line.strip().rstrip(":")
            if cleaned.lower() in _KNOWN_HEADINGS and 2 <= len(cleaned) <= 60:
                headings.append(HeadingCandidate(cleaned, page_number, 2))
    return headings


def extract_pdf(data: bytes) -> ExtractionResult:
    """Extract page-level text from PDF bytes with all safety limits."""
    validate_upload(data)
    try:
        doc = fitz.open(stream=data, filetype="pdf")
    except Exception as exc:  # corrupt input etc.
        raise PdfExtractionError("PDF okunamadı; dosya bozuk olabilir.") from exc

    try:
        if doc.needs_pass:
            raise PdfExtractionError("Şifreli PDF desteklenmiyor.")

        page_count = doc.page_count
        if page_count > MAX_PAGES:
            raise PdfExtractionError(
                f"Doküman çok uzun (en fazla {MAX_PAGES} sayfa)."
            )

        # Metadata (optional; absence never fails extraction)
        meta = doc.metadata or {}
        metadata_title = (meta.get("title") or "").strip() or None
        metadata_author = (meta.get("author") or "").strip() or None

        # Empty PDFs (0 pages) are classified failed — no new status.
        if page_count == 0:
            return ExtractionResult(
                page_count=0,
                pages=[],
                status="failed",
                skipped_pages=[],
                total_chars=0,
                text_truncated=False,
                metadata_title=metadata_title,
                metadata_author=metadata_author,
                headings=[],
            )

        headings = _detect_headings(doc, page_count)

        pages: list[PageText] = []
        skipped_pages: list[int] = []
        total_chars = 0
        text_truncated = False

        for index in range(page_count):
            page_number = index + 1
            text = repair_extracted_text(doc[index].get_text("text") or "")

            if len(text) > MAX_PAGE_CHARS:
                # Report, do not silently empty the page.
                skipped_pages.append(page_number)
                pages.append(PageText(page_number, "", 0, skipped=True))
                continue

            if total_chars + len(text) > MAX_TOTAL_CHARS:
                text_truncated = True
                remaining = MAX_TOTAL_CHARS - total_chars
                if remaining > 0:
                    text = text[:remaining]
                    total_chars += len(text)
                    pages.append(PageText(page_number, text, len(text)))
                else:
                    pages.append(PageText(page_number, "", 0))
                continue

            total_chars += len(text)
            pages.append(PageText(page_number, text, len(text)))

        empty = sum(
            1 for p in pages
            if not p.skipped and p.character_count < MIN_CHARS_PER_TEXT_PAGE
        )
        scanned = page_count > 0 and (empty / page_count) >= SCANNED_EMPTY_RATIO

        return ExtractionResult(
            page_count=page_count,
            pages=pages,
            status="scanned_or_image_only" if scanned else "ready",
            skipped_pages=skipped_pages,
            total_chars=total_chars,
            text_truncated=text_truncated,
            metadata_title=metadata_title,
            metadata_author=metadata_author,
            headings=headings,
        )
    finally:
        doc.close()
