"""Phase A diagnostic: compare extraction methods on the SAME PDF.

Usage:
  .venv/Scripts/python.exe scripts/diagnose_pdf_unicode.py <path-to-pdf>

Prints, per method, the characters around known-damaged words with
their exact Unicode code points and font spans (rawdict). Also tries
pypdf/pdfminer if installed and reports whether tesseract exists.
Read-only: never writes files, never touches any database.
"""

from __future__ import annotations

import sys
from pathlib import Path

TARGET_WORDS = ("university", "artificial", "education", "haenlein", "california")


def _show(label: str, text: str) -> None:
    print(f"\n=== {label} ===")
    lowered = text.lower()
    for word in TARGET_WORDS:
        # find damaged variant: word with any char replaced by non-ascii
        idx = lowered.find(word)
        if idx >= 0:
            seg = text[idx : idx + len(word)]
            print(f"  clean hit  {word}: {seg!r}  U+{' '.join(f'{ord(c):04X}' for c in seg)}")
        else:
            # fuzzy: first letters
            frag = word[:4]
            j = lowered.find(frag[:2])
            print(f"  no clean hit for {word!r}; first2 at {j}: {text[max(0,j-2):j+len(word)+2]!r}" if j >= 0 else f"  no hit for {word!r}")


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit("usage: diagnose_pdf_unicode.py <pdf-path>")
    path = Path(sys.argv[1])
    data = path.read_bytes()
    print(f"file: {path}  bytes={len(data)}")

    import fitz

    doc = fitz.open(stream=data, filetype="pdf")
    print(f"pymupdf pages={doc.page_count} metadata={doc.metadata}")

    # Method 1: get_text("text")
    text1 = "\n".join(page.get_text("text") or "" for page in doc)
    _show('get_text("text")', text1)

    # Method 2: rawdict chars (font + codepoints, no application repair)
    print("\n=== get_text('rawdict') damaged-window chars ===")
    shown = 0
    for pno, page in enumerate(doc, start=1):
        raw = page.get_text("rawdict")
        for block in raw.get("blocks", []):
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    chars = span.get("chars", [])
                    seg = "".join(c.get("c", "") for c in chars)
                    low = seg.lower()
                    if any(w[:4] in low for w in TARGET_WORDS) and any(ord(c) > 127 for c in seg):
                        print(f"  p{pno} font={span.get('font')!r} size={span.get('size')} text={seg!r}")
                        for c in chars:
                            if ord(c.get("c", " ")) > 127:
                                print(f"    suspicious char {c.get('c')!r} U+{ord(c['c']):04X} origin={c.get('origin')}")
                        shown += 1
                        if shown >= 8:
                            break
                if shown >= 8:
                    break
            if shown >= 8:
                break
        if shown >= 8:
            break
    if shown == 0:
        print("  (no non-ascii chars in target-word spans via rawdict)")

    # Method 3: fonts + ToUnicode presence
    print("\n=== fonts (page 1) ===")
    try:
        for f in doc[0].get_fonts(full=True):
            print(" ", f)
    except Exception as exc:  # noqa: BLE001
        print("  unavailable:", type(exc).__name__)

    # Method 4: alternative engines if installed (no install attempted)
    for mod in ("pypdf", "pdfminer"):
        try:
            __import__(mod)
            print(f"\n=== {mod}: installed (run its extractor separately to compare) ===")
        except ImportError:
            print(f"\n=== {mod}: not installed ===")

    import shutil

    print("\ntesseract on PATH:", shutil.which("tesseract") or "NOT FOUND")


if __name__ == "__main__":
    main()
