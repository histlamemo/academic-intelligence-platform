"""Shared pytest fixtures: in-memory database and synthetic PDF builders.

Synthetic PDFs are generated with PyMuPDF (already an approved dependency)
so the test pipeline works before real sample papers are provided.
They are clearly test fixtures, never presented as real academic papers.
"""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker


@pytest.fixture()
def db_session():
    """Fresh in-memory SQLite DB with FK enforcement on."""
    from aip import models

    engine = create_engine("sqlite:///:memory:", future=True)

    @event.listens_for(engine, "connect")
    def _fk(dbapi_connection, _record):
        cur = dbapi_connection.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()
        dbapi_connection.commit()

    models.Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    session = factory()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def make_clean_pdf_bytes() -> bytes:
    """Synthetic well-formatted paper: 5 references, all cited (Smith, 2020)."""
    import fitz  # PyMuPDF

    doc = fitz.open()
    page = doc.new_page()
    lines = [
        "A Synthetic Clean Study",
        "",
        "Introduction text here (Smith, 2020).",
        "",
        "References",
        "Smith, J. (2020). A clean synthetic title. Journal of Examples, 1(1), 1-10. https://doi.org/10.1000/clean.2020.001",
        "Doe, A. (2019). Another clean synthetic title. Journal of Examples, 2(1), 11-20. https://doi.org/10.1000/clean.2019.002",
        "Lee, K. (2021). Third clean synthetic title. Journal of Examples, 3(1), 21-30. https://doi.org/10.1000/clean.2021.003",
        "Brown, M. (2018). Fourth clean synthetic title. Journal of Examples, 4(1), 31-40. https://doi.org/10.1000/clean.2018.004",
        "White, R. (2022). Fifth clean synthetic title. Journal of Examples, 5(1), 41-50. https://doi.org/10.1000/clean.2022.005",
    ]
    page.insert_text((72, 72), "\n".join(lines), fontsize=10)
    data = doc.tobytes()
    doc.close()
    return data


def make_flawed_pdf_bytes() -> bytes:
    """Synthetic paper with deliberate flaws: an uncited reference, a DOI
    mismatch placeholder, and duplicate entries (for later-stage tests)."""
    import fitz  # PyMuPDF

    doc = fitz.open()
    page = doc.new_page()
    lines = [
        "A Synthetic Flawed Study",
        "",
        "Text citing a missing source (Ghost, 1999) and (Smith, 2020).",
        "",
        "References",
        "Smith, J. (2020). A clean synthetic title. Journal of Examples, 1(1), 1-10. https://doi.org/10.1000/clean.2020.001",
        "Smith, J. (2020). A clean synthetic title. Journal of Examples, 1(1), 1-10. https://doi.org/10.1000/clean.2020.001",
        "Orphan, O. (2015). Never cited synthetic title. Journal of Examples, 9(1), 90-99.",
    ]
    page.insert_text((72, 72), "\n".join(lines), fontsize=10)
    data = doc.tobytes()
    doc.close()
    return data


@pytest.fixture()
def clean_pdf_bytes() -> bytes:
    return make_clean_pdf_bytes()


@pytest.fixture()
def flawed_pdf_bytes() -> bytes:
    return make_flawed_pdf_bytes()


def make_multipage_pdf_bytes(num_pages: int = 3) -> bytes:
    import fitz

    doc = fitz.open()
    for i in range(1, num_pages + 1):
        page = doc.new_page()
        page.insert_text(
            (72, 72),
            f"Sayfa {i} icerigi. Bu sayfa metin icerir. https://doi.org/10.1000/multipage.{i:03d}",
            fontsize=11,
        )
    data = doc.tobytes()
    doc.close()
    return data


def make_scanned_pdf_bytes() -> bytes:
    """Image-only PDF (no text layer): must be detected as scanned."""
    import fitz

    doc = fitz.open()
    page = doc.new_page()
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 200, 200))
    pix.clear_with(180)
    page.insert_image(page.rect, pixmap=pix)
    data = doc.tobytes()
    doc.close()
    return data


@pytest.fixture()
def multipage_pdf_bytes() -> bytes:
    return make_multipage_pdf_bytes()


@pytest.fixture()
def scanned_pdf_bytes() -> bytes:
    return make_scanned_pdf_bytes()
