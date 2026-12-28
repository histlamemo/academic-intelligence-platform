"""Stage 4 Step 2 tests: in-text citation extraction patterns."""

from __future__ import annotations

from aip.audit.citations import extract_citations


def _page(text: str, number: int = 1):
    return [(number, text)]


def test_parenthetical_single():
    cites = extract_citations(_page("Prior work (Smith, 2020) shows this."))
    assert len(cites) == 1
    assert cites[0].surname == "Smith"
    assert cites[0].year == 2020
    assert cites[0].page_number == 1


def test_parenthetical_two_authors_turkish_and_ampersand():
    cites = extract_citations(_page("(Smith ve Jones, 2021) ve (Doe & Brown, 2019)."))
    surnames = [c.surname for c in cites]
    assert surnames == ["Smith", "Doe"]
    assert [c.year for c in cites] == [2021, 2019]


def test_narrative_citation():
    cites = extract_citations(_page("Smith (2020) demonstrated the effect."))
    assert any(c.surname == "Smith" and c.year == 2020 for c in cites)


def test_multiple_citations_one_parenthesis():
    cites = extract_citations(_page("Evidence grows (Doe, 2019; Lee, 2021)."))
    assert [(c.surname, c.year) for c in cites] == [("Doe", 2019), ("Lee", 2021)]


def test_secondary_citation_flagged():
    cites = extract_citations(_page("(Smith, 2020, akt. Doe, 2019)"))
    assert cites and cites[0].is_secondary is True


def test_bibliography_section_excluded():
    pages = [
        (1, "Body text (Smith, 2020).\n\nReferences\nSmith, J. (2020). Title. Journal."),
        (2, "Doe, A. (2019). Another title. Journal."),
    ]
    cites = extract_citations(pages)
    # Only the body citation; bibliography years must not be extracted
    # as in-text citations (the (2019) entry pattern on page 2 included).
    assert [(c.surname, c.year) for c in cites] == [("Smith", 2020)]


def test_chapter_page_suffix_tolerated():
    cites = extract_citations(_page("(Smith, 2020, s. 12)"))
    assert any(c.surname == "Smith" and c.year == 2020 for c in cites)


def test_plain_parentheses_without_year_ignored():
    cites = extract_citations(_page("(see Figure 3) and (n = 42)"))
    assert cites == []
