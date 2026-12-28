"""OpenAlex/Crossref client tests — fully mocked, no network (Stage 3)."""

from __future__ import annotations

import io
import json
import urllib.error

import pytest

from aip.literature import client, crossref, openalex
from aip.literature.client import LiteratureUnavailable


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _install_json(monkeypatch, payload: dict):
    captured = {}

    def fake_urlopen(request, timeout=None):
        captured["url"] = request.full_url
        captured["timeout"] = timeout
        return FakeResponse(json.dumps(payload).encode("utf-8"))

    monkeypatch.setattr(client.urllib.request, "urlopen", fake_urlopen)
    return captured


OPENALEX_WORK = {
    "id": "https://openalex.org/W123",
    "doi": "https://doi.org/10.1000/Example.2020",
    "title": "An Example Work",
    "publication_year": 2020,
    "authorships": [{"author": {"display_name": "Jane Doe"}}],
    "primary_location": {"source": {"display_name": "Journal of Examples"}},
}

CROSSREF_ITEM = {
    "DOI": "10.1000/example.2020",
    "title": ["An Example Work"],
    "author": [{"given": "Jane", "family": "Doe"}],
    "issued": {"date-parts": [[2020]]},
    "container-title": ["Journal of Examples"],
}


def test_openalex_search_maps_record(monkeypatch):
    captured = _install_json(monkeypatch, {"results": [OPENALEX_WORK]})
    records = openalex.search("example")
    assert len(records) == 1
    rec = records[0]
    assert rec.source == "openalex"
    assert rec.doi_normalized == "10.1000/example.2020"
    assert rec.title == "An Example Work"
    assert rec.authors == ["Jane Doe"]
    assert rec.year == 2020
    assert "search=example" in captured["url"]


def test_openalex_keyless_and_key_behavior(monkeypatch):
    # NOTE: each _install_json call installs a NEW capture dict; the
    # assertion must read the dict returned by the latest install.
    captured = _install_json(monkeypatch, {"results": []})
    monkeypatch.delenv("OPENALEX_API_KEY", raising=False)
    openalex.search("x")
    assert "api_key=" not in captured["url"]

    captured = _install_json(monkeypatch, {"results": []})
    monkeypatch.setenv("OPENALEX_API_KEY", "test-key-value")
    openalex.search("x")
    assert "api_key=test-key-value" in captured["url"]


def test_crossref_search_maps_record(monkeypatch):
    captured = _install_json(monkeypatch, {"message": {"items": [CROSSREF_ITEM]}})
    monkeypatch.delenv("CROSSREF_MAILTO", raising=False)
    records = crossref.search("example work")
    assert len(records) == 1
    rec = records[0]
    assert rec.source == "crossref"
    assert rec.title == "An Example Work"
    assert rec.authors == ["Jane Doe"]
    assert rec.venue == "Journal of Examples"
    assert "mailto=" not in captured["url"]


def test_crossref_mailto_sent_when_set(monkeypatch):
    captured = _install_json(monkeypatch, {"message": {"items": []}})
    monkeypatch.setenv("CROSSREF_MAILTO", "user@example.edu")
    crossref.search("x")
    assert "mailto=user%40example.edu" in captured["url"]


def test_get_by_doi_404_returns_none(monkeypatch):
    def fake_urlopen(request, timeout=None):
        raise urllib.error.HTTPError(
            request.full_url, 404, "Not Found", hdrs=None, fp=None
        )

    monkeypatch.setattr(client.urllib.request, "urlopen", fake_urlopen)
    assert openalex.get_by_doi("10.1000/missing") is None
    assert crossref.get_by_doi("10.1000/missing") is None


def test_rate_limit_retries_then_succeeds(monkeypatch):
    calls = {"n": 0}

    def fake_urlopen(request, timeout=None):
        calls["n"] += 1
        if calls["n"] == 1:
            raise urllib.error.HTTPError(
                request.full_url, 429, "Too Many", hdrs={"Retry-After": "0"}, fp=None
            )
        return FakeResponse(json.dumps({"results": []}).encode("utf-8"))

    monkeypatch.setattr(client.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(client.time, "sleep", lambda s: None)
    assert openalex.search("x") == []
    assert calls["n"] == 2


def test_persistent_network_failure_raises_unavailable(monkeypatch):
    def fake_urlopen(request, timeout=None):
        raise urllib.error.URLError("no route")

    monkeypatch.setattr(client.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(client.time, "sleep", lambda s: None)
    with pytest.raises(LiteratureUnavailable) as excinfo:
        openalex.search("x")
    assert excinfo.value.reason == "network_error"
    # Credentials/URLs must never leak into the exception message:
    assert "api.openalex.org" not in str(excinfo.value)


def test_openalex_key_not_in_error_message(monkeypatch):
    monkeypatch.setenv("OPENALEX_API_KEY", "super-secret-key-123")

    def fake_urlopen(request, timeout=None):
        raise urllib.error.HTTPError(
            request.full_url, 500, "boom", hdrs=None, fp=None
        )

    monkeypatch.setattr(client.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(client.time, "sleep", lambda s: None)
    with pytest.raises(LiteratureUnavailable) as excinfo:
        openalex.search("x")
    assert "super-secret-key-123" not in str(excinfo.value)
