"""Normalized literature record contract shared by both API clients.

Clients map raw API JSON into LiteratureRecord; the cache persists it
into literature_results. Missing fields become None / [] — never errors.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class LiteratureRecord(BaseModel):
    source: Literal["openalex", "crossref"]
    external_id: str
    doi_normalized: str | None = None
    title: str | None = None
    authors: list[str] = Field(default_factory=list)
    year: int | None = None
    venue: str | None = None
    raw: dict = Field(default_factory=dict)
