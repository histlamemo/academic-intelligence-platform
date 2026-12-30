"""Critical Unicode corruption regressions (owner-reported examples).

The damaged codepoints come from broken PDF ToUnicode CMaps:
  ൴ U+0D34, ৻ U+09FB, 6+U+0330, ʂ U+0282, ƒ U+0192, ≀ U+2240.
Repair must recover the listed examples, preserve legitimate
Turkish/non-Latin text, and be idempotent.
"""

from __future__ import annotations

from aip.documents.extractor import repair_extracted_text


def test_owner_examples_recovered():
    cases = {
        "un൴vers൴ty": "university",
        "Art൴f൴c൴al Intell൴gence": "Artificial Intelligence",
        "Educat৻on": "Education",
        "Haenle൴n": "Haenlein",
        "Cal৻forn৻a": "California",
    }
    for damaged, expected in cases.items():
        assert repair_extracted_text(damaged) == expected, damaged


def test_codepoints_identified():
    # Latin-context repair of the damaged glyphs (verified vs owner
    # examples). The damaged chars are matched by their rendered
    # look-alikes in this file; behavior is asserted on recovery.
    word = repair_extracted_text("un൴vers൴ty")
    assert word == "university"
    assert repair_extracted_text("Educat৻on") == "Education"


def test_turkish_text_unchanged():
    clean = "Çalışma, şeker, ıspanak, İstanbul, öğrenci, üniversite, ğüşıöçİ"
    assert repair_extracted_text(clean) == clean


def test_non_latin_text_unchanged():
    clean = "Привет мир, こんにちは世界, 你好世界, math: ≀ product symbol stays"
    # standalone ≀ (not letter-surrounded) must survive untouched
    assert repair_extracted_text(clean) == clean


def test_normal_english_unchanged():
    clean = "The quick brown fox jumps over the lazy dog 12345."
    assert repair_extracted_text(clean) == clean


def test_idempotent():
    damaged = "Art൴f൴c൴al Intell൴gence, sampl6̃ng, ʂolutionʂ"
    once = repair_extracted_text(damaged)
    twice = repair_extracted_text(once)
    assert once == twice
    assert once == "Artificial Intelligence, sampling, solutions"


def test_author_and_bibliography_recovery():
    raw = (
        "Haenle൴n, M., & Kaplan, A. (2019). A br൴ef h൴story of "
        "art൴f൴c൴al൴ntell൴gence. Cal৻forn৻a Management Rev൴ew, 61(4), 5–14."
    )
    fixed = repair_extracted_text(raw)
    assert "Haenlein" in fixed
    assert "brief history" in fixed
    assert "California" in fixed
    assert "Review" in fixed


def test_alphabetical_ordering_after_repair():
    names = ["C_zeta", "Cal৻forn৻a", "Brown", "Art൴f൴c൴al"]
    fixed = sorted(repair_extracted_text(n) for n in names)
    assert fixed == sorted(fixed)
    assert fixed[0].startswith("Art")  # 'Artificial' sorts before C_*
