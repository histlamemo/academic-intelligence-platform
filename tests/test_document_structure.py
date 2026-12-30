"""Milestone 4 (Document Intelligence) tests: sections, hierarchy,
document types, confidence, traceability, regression safety."""

from __future__ import annotations

from types import SimpleNamespace

from aip.documents.structure import (
    DocumentType,
    SectionKind,
    analyze_structure,
)


def page(number: int, *lines: str):
    return SimpleNamespace(page_number=number, text="\n".join(lines))


def kinds(result):
    def walk(sections):
        for s in sections:
            yield s
            yield from walk(s.children)

    return [s.kind for s in walk(result.sections)]


# --- Turkish / English heading recognition --------------------------------

def test_english_sections_detected():
    pages = [
        page(1, "Abstract", "This study investigates examples.", "", "1. Introduction", "Background text here."),
        page(2, "2. Methodology", "We used surveys.", "", "3. Results", "Outcome one."),
        page(3, "4. Discussion", "Interpreting the outcome.", "", "5. Conclusion", "Final remarks.", "", "References", "Smith, J. (2020). Title."),
    ]
    result = analyze_structure(pages)
    assert SectionKind.ABSTRACT in kinds(result)
    assert SectionKind.INTRODUCTION in kinds(result)
    assert SectionKind.METHODOLOGY in kinds(result)
    assert SectionKind.RESULTS in kinds(result)
    assert SectionKind.REFERENCES in kinds(result)


def test_turkish_sections_detected():
    pages = [
        page(1, "Özet", "Bu çalışma örnekleri inceler.", "", "Giriş", "Arka plan metni."),
        page(2, "Yöntem", "Anket uygulandı.", "", "Bulgular", "Birinci sonuç.", "", "Tartışma", "Yorumlar.", "", "Sonuç", "Kapanış.", "", "Kaynakça", "Smith, J. (2020). Başlık."),
    ]
    result = analyze_structure(pages)
    assert SectionKind.ABSTRACT in kinds(result)
    assert SectionKind.INTRODUCTION in kinds(result)
    assert SectionKind.METHODOLOGY in kinds(result)
    assert SectionKind.RESULTS in kinds(result)
    assert SectionKind.DISCUSSION in kinds(result)
    assert SectionKind.CONCLUSION in kinds(result)
    assert SectionKind.REFERENCES in kinds(result)
    assert result.language == "tr"


# --- Section boundaries + multi-page ----------------------------------------

def test_section_boundaries_and_multipage_content():
    pages = [
        page(1, "Abstract", "Page one abstract text."),
        page(2, "still abstract on page two.", "", "Introduction", "Intro starts here."),
        page(3, "More intro content.", "", "References", "Smith, J. (2020). Title."),
    ]
    result = analyze_structure(pages)
    abstract = next(s for s in result.sections if s.kind == SectionKind.ABSTRACT)
    assert abstract.start_page == 1
    assert abstract.end_page == 2
    assert "still abstract" in abstract.content
    references = next(s for s in result.sections if s.kind == SectionKind.REFERENCES)
    assert references.start_page == 3


# --- Nested headings: subsections must not become top-level -----------------

def test_numbered_subsections_stay_nested():
    pages = [
        page(1, "1. Introduction", "Intro body.", "", "1.1 Background", "Background body.", "", "1.2 Scope", "Scope body."),
        page(2, "2. Results", "Results body.", "", "2.1 First outcome", "Outcome body."),
    ]
    result = analyze_structure(pages)
    top_numbers = [s.title for s in result.sections]
    assert any(t.startswith("1. Introduction") for t in top_numbers)
    assert any(t.startswith("2. Results") for t in top_numbers)
    # 1.1 / 1.2 / 2.1 must NOT appear as top-level sections
    assert not any(t.startswith("1.1") for t in top_numbers)
    assert not any(t.startswith("2.1") for t in top_numbers)
    intro = next(s for s in result.sections if s.title.startswith("1. Introduction"))
    child_titles = [c.title for c in intro.children]
    assert any(t.startswith("1.1") for t in child_titles)
    assert any(t.startswith("1.2") for t in child_titles)


# --- Missing sections are informational --------------------------------------

def test_missing_sections_reported_not_invented():
    pages = [
        page(1, "Abstract", "Short abstract.", "", "References", "Smith, J. (2020). Title."),
    ]
    result = analyze_structure(pages, metadata_title="A Study", metadata_author="Doe, Jane")
    assert SectionKind.METHODOLOGY not in kinds(result)
    assert SectionKind.METHODOLOGY in result.missing_expected or result.document_type.value == "unknown"


# --- Document type classification -------------------------------------------

def test_thesis_classification():
    pages = [
        page(1, "Özet", "Bu tez örnekleri inceler.", "", "Giriş", "Giriş metni."),
        page(2, "Yöntem", "Yöntem metni.", "", "Bulgular", "Bulgular metni.", "", "Kaynakça", "Smith, J. (2020). Başlık."),
        page(3, "Ankara Üniversitesi Sosyal Bilimler Enstitüsü yüksek lisans tezi."),
    ]
    result = analyze_structure(pages)
    assert result.document_type == DocumentType.THESIS
    assert result.type_confidence >= 0.5


def test_journal_article_classification():
    pages = [
        page(1, "Abstract", "Study abstract.", "", "Introduction", "Intro."),
        page(2, "Results", "Journal of Examples, 12(3), 45-60. Outcome.", "", "References", "Smith, J. (2020). Title."),
    ]
    result = analyze_structure(
        pages, metadata_title="A Study", metadata_author="Jane Doe"
    )
    assert result.document_type == DocumentType.JOURNAL_ARTICLE


def test_unknown_structure_safe():
    pages = [page(1, "Just ordinary prose without any headings at all.", "More prose continues here.")]
    result = analyze_structure(pages)
    assert result.document_type == DocumentType.UNKNOWN
    assert result.sections == []
    assert result.missing_expected == []


# --- Confidence semantics -----------------------------------------------------

def test_confidence_is_heuristic_and_bounded():
    pages = [page(1, "Abstract", "Text.", "", "1. Introduction", "Text.")]
    result = analyze_structure(pages)
    for s in result.sections:
        assert 0.0 <= s.confidence <= 1.0
    assert 0.0 <= result.type_confidence <= 1.0


# --- Traceability -----------------------------------------------------------

def test_page_traceability_preserved():
    pages = [
        page(1, "Introduction", "Body one."),
        page(2, "Body two.", "", "References", "Doe, J. (2020). Title."),
        page(3, "Acknowledgements", "Thanks to all."),
    ]
    result = analyze_structure(pages)
    intro = next(s for s in result.sections if s.kind == SectionKind.INTRODUCTION)
    refs = next(s for s in result.sections if s.kind == SectionKind.REFERENCES)
    assert intro.start_page == 1 and intro.end_page == 2
    assert refs.start_page == 2


# --- Regression: references detection untouched --------------------------------

def test_structure_does_not_break_reference_extraction():
    from aip.audit.references import extract_references

    pages = [
        (1, "Intro (Smith, 2020).\n\nReferences\nSmith, J. (2020). A title. Journal, 1(1), 1-2.\nDoe, A. (2019). Another title. Journal, 2(1), 3-4.\n"),
    ]
    refs = extract_references(pages)
    assert len(refs) == 2
