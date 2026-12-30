"""Generate reproducible synthetic demo PDFs (Stage 6, Step 2).

Outputs (gitignored under data/demo/):
  clean_paper.pdf   — correctly formatted paper, all works cited
  flawed_paper.pdf  — ghost citation, duplicate entry, orphan entry,
                      missing DOI, non-URL DOI

Run:  .venv/Scripts/python.exe scripts/make_demo_pdfs.py
The demo database is separate (data/demo/demo.db); production data
in data/aip.db is never touched by the demo walkthrough.
"""

from __future__ import annotations

from pathlib import Path

import fitz

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "data" / "demo"


def _pdf(lines: list[str], title: str, author: str) -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    y = 72
    for line in lines:
        size = 16 if line == title else 11
        if line in {"Abstract", "References"}:
            size = 13
        page.insert_text((72, y), line, fontsize=size)
        y += 22 if size > 11 else 16
    doc.set_metadata({"title": title, "author": author})
    data = doc.tobytes()
    doc.close()
    return data


CLEAN_LINES = [
    "Effects of Structured Feedback on Student Writing",
    "Abstract",
    "This synthetic study examines how structured feedback affects student writing quality over one semester.",
    "1. Introduction",
    "Prior work (Smith, 2020) and (Doe, 2019) suggests feedback matters. Lee (2021) extended this line of research.",
    "2. Methodology",
    "We collected writing samples from three cohorts and coded them with a shared rubric (Brown, 2018).",
    "3. Results",
    "The intervention group improved measurably (White, 2022).",
    "4. Conclusion",
    "Structured feedback shows a consistent positive association with writing quality.",
    "References",
    "Brown, M. (2018). Fourth clean synthetic title. Journal of Examples, 4(1), 31-40. https://doi.org/10.1000/clean.2018.004",
    "Doe, A. (2019). Another clean synthetic title. Journal of Examples, 2(1), 11-20. https://doi.org/10.1000/clean.2019.002",
    "Lee, K. (2021). Third clean synthetic title. Journal of Examples, 3(1), 21-30. https://doi.org/10.1000/clean.2021.003",
    "Smith, J. (2020). A clean synthetic title. Journal of Examples, 1(1), 1-10. https://doi.org/10.1000/clean.2020.001",
    "White, R. (2022). Fifth clean synthetic title. Journal of Examples, 5(1), 41-50. https://doi.org/10.1000/clean.2022.005",
]

FLAWED_LINES = [
    "A Study With Several Citation Problems",
    "Abstract",
    "This synthetic flawed paper deliberately contains citation problems for demonstration.",
    "1. Introduction",
    "Text citing a missing source (Ghost, 1999) and a real one (Smith, 2020).",
    "2. Methodology",
    "Methods are described briefly (Doe, 2019).",
    "References",
    "Doe, A., 2019 Another clean synthetic title. Journal of Examples, 2, 11-20. 10.9999/not-a-real-doi-at-all-here",
    "Orphan, O. (2015). Never cited synthetic title. Journal of Examples, 9(1), 90-99.",
    "Smith, J. (2020). A clean synthetic title. Journal of Examples, 1(1), 1-10. https://doi.org/10.1000/clean.2020.001",
    "Smith, J. (2020). A clean synthetic title. Journal of Examples, 1(1), 1-10. https://doi.org/10.1000/clean.2020.001",
]


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    clean = _pdf(
        CLEAN_LINES,
        title="Effects of Structured Feedback on Student Writing",
        author="Jane Smith",
    )
    flawed = _pdf(
        FLAWED_LINES,
        title="A Study With Several Citation Problems",
        author="Oliver Orphan",
    )
    (OUT_DIR / "clean_paper.pdf").write_bytes(clean)
    (OUT_DIR / "flawed_paper.pdf").write_bytes(flawed)
    print(f"Wrote {OUT_DIR / 'clean_paper.pdf'} ({len(clean)} bytes)")
    print(f"Wrote {OUT_DIR / 'flawed_paper.pdf'} ({len(flawed)} bytes)")


if __name__ == "__main__":
    main()
