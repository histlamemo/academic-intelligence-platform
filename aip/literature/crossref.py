"""Crossref client: bibliographic search + DOI record lookup.

Polite pool: when CROSSREF_MAILTO is set it is sent as the mailto
parameter. A 404 from /works/{doi} means "no such record" -> None,
never an error about the citing document (Stage 4 will label it
checked_not_found, not invalid).
"""

from __future__ import annotations

import urllib.parse

from aip import config
from aip.doi import normalize_doi
from aip.literature import client
from aip.literature.schemas import LiteratureRecord

BASE_URL = "https://api.crossref.org/works"


def _params(extra: dict) -> dict:
    params = dict(extra)
    mailto = config.crossref_mailto()
    if mailto:
        params["mailto"] = mailto
    return params


def _to_record(item: dict) -> LiteratureRecord | None:
    if not isinstance(item, dict) or not item.get("DOI"):
        return None
    authors: list[str] = []
    for author in item.get("author") or []:
        if isinstance(author, dict):
            given = author.get("given") or ""
            family = author.get("family") or ""
            name = f"{given} {family}".strip()
            if name:
                authors.append(name)
    year = None
    issued = (item.get("issued") or {}).get("date-parts") or []
    if issued and isinstance(issued[0], list) and issued[0]:
        try:
            year = int(issued[0][0])
        except (TypeError, ValueError):
            year = None
    venue = None
    container = item.get("container-title") or []
    if container:
        venue = str(container[0])
    titles = item.get("title") or []
    return LiteratureRecord(
        source="crossref",
        external_id=str(item["DOI"]),
        doi_normalized=normalize_doi(item.get("DOI")),
        title=str(titles[0]) if titles else None,
        authors=authors,
        year=year,
        venue=venue,
        raw=item,
    )


def search(query: str, rows: int = 10) -> list[LiteratureRecord]:
    if not query.strip():
        return []
    rows = max(1, min(rows, 25))
    data = client.get_json(
        BASE_URL,
        _params({"query.bibliographic": query.strip(), "rows": rows}),
    )
    items = (data.get("message") or {}).get("items") or []
    records = [_to_record(i) for i in items if isinstance(i, dict)]
    return [r for r in records if r is not None]


def get_by_doi(doi: str) -> LiteratureRecord | None:
    normalized = normalize_doi(doi)
    if not normalized:
        return None
    url = f"{BASE_URL}/{urllib.parse.quote(normalized, safe='')}"
    try:
        data = client.get_json(url, _params({}))
    except client.LiteratureUnavailable as exc:
        if exc.reason == "not_found":
            return None
        raise
    message = data.get("message") or {}
    return _to_record(message)
