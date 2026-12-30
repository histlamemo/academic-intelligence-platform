"""Owner UAT regressions (real-world PDF):

1. Glyph-damaged Turkish letters (ı/ş/İ) are repaired at extraction.
2. Body lines starting with numbers / e-mails / statistics are NOT
   promoted to document sections.
3. Documents page no longer shows raw PDF metadata title/author.
"""

from __future__ import annotations

from types import SimpleNamespace

from aip.documents.extractor import repair_extracted_text
from aip.documents.structure import analyze_structure


def page(number: int, *lines: str):
    return SimpleNamespace(page_number=number, text="\n".join(lines))


def test_glyph_repair_turkish_letters():
    damaged = "Bart൴n Un൴vers൴ty, Teknoloj৻ler৻Derg৻s৻, Art൴f൴c൴al ൴ntell൴gence"
    fixed = repair_extracted_text(damaged)
    # Latin-context rule: damaged vowels inside Latin words -> 'i'.
    # ("Bartın" with dotless ı would only apply standalone; inside the
    # Latin word "Bartın" the intended letter here is i.)
    assert "Bartin" in fixed
    assert "University" in fixed and "Üniversitesi" not in fixed
    assert "Artificial" in fixed and "intelligence" in fixed
    assert "൴" not in fixed and "৻" not in fixed


def test_stored_damaged_text_repaired_on_read():
    """Previously ingested rows keep damaged stored text; every read
    path (structure, service, citations) must repair on read so the
    UI never shows glyph damage for existing documents."""
    from aip.documents.structure import _page_text

    stored = SimpleNamespace(
        page_number=1,
        extracted_text="The effect of sampl6̃ng error on convergence",
    )
    assert "sampling" in _page_text(stored)


def test_stored_reference_text_repaired_on_read():
    """References persisted BEFORE extraction repair keep damaged text.

    Every consumer that displays or matches them must repair on read so
    existing documents render cleanly without re-upload (owner UAT:
    'sampl6ẵng error on convergence' in stored findings).
    """
    from aip.documents.extractor import repair_reference_text

    damaged = "Anderson, J. C., & Gerb6̃ng, D. W. (1984). The effect of sampl6̃ng error"
    assert repair_reference_text(damaged) == (
        "Anderson, J. C., & Gerbing, D. W. (1984). The effect of sampling error"
    )
    assert repair_reference_text(None) is None


def test_glyph_repair_is_noop_on_clean_text():
    clean = "Normal Türkçe metin: şeker, ıspanak, İstanbul."
    assert repair_extracted_text(clean) == clean


def test_glyph_repair_second_uAT_pattern():
    """Second real-world pattern (owner screenshot): i -> '6'+combining
    tilde (U+0330), s -> ʂ (U+0282)."""
    damaged = "The effect of sampl6̃ng error on convergence, ʂolutionʂ"
    fixed = repair_extracted_text(damaged)
    assert "sampling" in fixed
    assert "solutions" in fixed
    assert "̃" not in fixed  # combining tilde sequence consumed


def test_number_like_body_lines_not_sections():
    pages = [
        page(
            1,
            "Abstract",
            "Ozette bu calisma ornekleri inceler.",
            "1, Ramazan GPT, 16 Ekim 2023",
            "az@gma൴l.com , Assoc. Prof. Dr., Bartın University",
            "2 Prof. Dr., Bartın University, Science Faculty, Bartın/Turkey, ryılmaz@bartın.edu.tr,",
        ),
        page(
            2,
            "Method",
            "Yontem bolumunun gercek govdesi buradadir.",
            "6 ile .94, (sayfa bu)",
            "3 alt boyut, 31 madde",
            "2 /sd= 3.20; RMSEA=.08, SRMR= .0416, GFI=.80, IFI=.95, CFI=.95,",
        ),
    ]
    result = analyze_structure(pages)
    titles = " | ".join(s.title for s in result.sections)
    assert "alt boyut" not in titles
    assert "@" not in titles
    assert "RMSEA" not in titles
    assert "Ramazan" not in titles
    # the genuine headings still detected
    assert any(s.kind.value == "abstract" for s in result.sections)


def test_every_word_repaired_not_only_examples():
    """Repair must apply to arbitrary words, not just the UAT examples."""
    samples = {
        "convergence": "convergence",  # control: clean word untouched
        "max6̃mum": "maximum",
        "l6̃kel6̃hood": "likelihood",
        "foundat6̃ons": "foundations",
        "ph6̃losoph6̃cal": "philosophical",
        "6̃ntell6̃gence": "intelligence",
    }
    for damaged, expected in samples.items():
        assert repair_extracted_text(damaged) == expected, damaged


def test_documents_page_has_no_metadata_title_author_display():
    import pathlib

    src = pathlib.Path("pages/documents.py").read_text(encoding="utf-8")
    assert "Başlık (PDF metadata)" not in src
    assert "Yazar (PDF metadata)" not in src
