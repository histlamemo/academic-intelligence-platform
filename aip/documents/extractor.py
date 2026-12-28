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
class ExtractionResult:
    page_count: int
    pages: list[PageText]
    status: str  # "ready" | "scanned_or_image_only"
    skipped_pages: list[int] = field(default_factory=list)
    total_chars: int = 0
    text_truncated: bool = False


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

        pages: list[PageText] = []
        skipped_pages: list[int] = []
        total_chars = 0
        text_truncated = False

        for index in range(page_count):
            page_number = index + 1
            text = doc[index].get_text("text") or ""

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
        )
    finally:
        doc.close()
