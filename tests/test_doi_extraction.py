"""Shared DOI service tests (Stage 3: aip/doi.py)."""

from __future__ import annotations

from aip.doi import extract_dois, normalize_doi, unique_dois


def test_normalize_strips_prefixes_and_lowercases():
    assert normalize_doi("https://doi.org/10.1000/XYZ.123") == "10.1000/xyz.123"
    assert normalize_doi("doi:10.1000/ABC") == "10.1000/abc"
    assert normalize_doi("  10.1001/J.Test.2020  ") == "10.1001/j.test.2020"


def test_normalize_trims_trailing_punctuation():
    assert normalize_doi("10.1000/xyz.") == "10.1000/xyz"
    assert normalize_doi("(10.1000/xyz)") == "10.1000/xyz"


def test_normalize_rejects_non_dois():
    assert normalize_doi("") is None
    assert normalize_doi(None) is None
    assert normalize_doi("10.1000") is None       # missing suffix
    assert normalize_doi("10.100/abc") is None    # registrant too short
    assert normalize_doi("not a doi at all") is None


def test_extract_from_url_and_text():
    text = "Bkz. https://doi.org/10.1000/Clean.2020.001 ve 10.1000/foo.bar, ayrıca (10.1000/baz)."
    assert extract_dois(text) == [
        "10.1000/clean.2020.001",
        "10.1000/foo.bar",
        "10.1000/baz",
    ]


def test_extract_preserves_duplicates_unique_dedupes():
    text = "10.1000/a 10.1000/A 10.1000/b"
    assert extract_dois(text) == ["10.1000/a", "10.1000/a", "10.1000/b"]
    assert unique_dois(text) == ["10.1000/a", "10.1000/b"]


def test_extract_ignores_false_positives():
    assert extract_dois("Sürüm 10.1000 ve oran 3.14") == []
    assert extract_dois("") == []
