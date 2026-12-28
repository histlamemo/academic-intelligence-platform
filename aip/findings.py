"""Helpers for working with Finding objects.

Keeping these helpers here (instead of inside the risk package) lets
future audit modules build findings without importing the risk engine.
"""

from __future__ import annotations

from aip.schemas import Finding


def unit_key_for_reference(reference_id: int) -> str:
    return f"ref:{reference_id}"


def unit_key_for_citation(citation_id: int) -> str:
    return f"cite:{citation_id}"


def make_finding(**kwargs) -> Finding:
    """Small convenience wrapper so call sites stay readable."""
    return Finding(**kwargs)
