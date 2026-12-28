"""OpenAlex client.

Decisions (approved): OPENALEX_API_KEY is optional; keyless access is
graceful. The old polite-pool/mailto behaviour is NOT relied upon
(2026 docs); mailto is never used as a quota booster. Known limitation:
keyless access cannot continue cursor pagination beyond the first
page, so Stage 3 search uses a simple per-page limit (default 10)
and does not paginate.
"""

from __future__ import annotations

from aip import config
from aip.doi import normalize_doi
from aip.literature import client
from aip.literature.schemas import LiteratureRecord

BASE_URL = "https://api.openalex.org/works"


def _params(extra: dict) -> dict:
    params = {
        "select": "id,doi,title,authorships,publication_year,primary_location",
    }
    params.update(extra)
    key = config.openalex_api_key()
    if key:
        params["api_key"] = key
    return params


def _to_record(work: dict) -> LiteratureRecord | None:
    if not isinstance(work, dict) or not work.get("id"):
        return None
    authors: list[str] = []
    for authorship in work.get("authorships") or []:
        if isinstance(authorship, dict):
            author = authorship.get("author") or {}
            name = author.get("display_name")
            if name:
                authors.append(str(name))
    venue = None
    location = work.get("primary_location") or {}
    if isinstance(location, dict):
        source = location.get("source") or {}
        if isinstance(source, dict):
            venue = source.get("display_name")
    year = work.get("publication_year")
    return LiteratureRecord(
        source="openalex",
        external_id=str(work["id"]),
        doi_normalized=normalize_doi(work.get("doi")),
        title=work.get("title"),
        authors=authors,
        year=int(year) if isinstance(year, int) else None,
        venue=venue,
        raw=work,
    )


def search(query: str, per_page: int = 10) -> list[LiteratureRecord]:
    """Search works. Returns [] on empty query; raises LiteratureUnavailable."""
    if not query.strip():
        return []
    per_page = max(1, min(per_page, 25))
    data = client.get_json(
        BASE_URL, _params({"search": query.strip(), "per-page": per_page})
    )
    results = data.get("results") or []
    records = [_to_record(w) for w in results if isinstance(w, dict)]
    return [r for r in records if r is not None]


def get_by_doi(doi: str) -> LiteratureRecord | None:
    """Fetch one work by DOI; None when OpenAlex has no such record."""
    normalized = normalize_doi(doi)
    if not normalized:
        return None
    try:
        data = client.get_json(f"{BASE_URL}/doi:{normalized}", _params({}))
    except client.LiteratureUnavailable as exc:
        if exc.reason == "not_found":
            return None
        raise
    return _to_record(data)
