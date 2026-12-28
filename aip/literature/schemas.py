"""Normalized literature record contract shared by both API clients.

Clients map raw API JSON into LiteratureRecord; the cache persists it
into literature_results. Missing fields become None / [] — never errors.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator


class LiteratureRecord(BaseModel):
    source: Literal["openalex", "crossref"]
    external_id: str
    doi_normalized: str | None = None
    title: str | None = None
    authors: list[str] = Field(default_factory=list)
    year: int | None = None
    venue: str | None = None
    raw: dict = Field(default_factory=dict)

    @field_validator("year", mode="before")
    @classmethod
    def _coerce_year(cls, value):
        """Tolerate string years from malformed metadata; else None."""
        if value is None or isinstance(value, int):
            return value
        text = str(value).strip()
        return int(text) if text.isdigit() else None

    @field_validator("authors", mode="before")
    @classmethod
    def _coerce_authors(cls, value):
        """Tolerate a single author string from malformed metadata."""
        if value is None:
            return []
        if isinstance(value, str):
            return [value] if value.strip() else []
        return value
