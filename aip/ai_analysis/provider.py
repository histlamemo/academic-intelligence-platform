"""Vendor-neutral AI provider interface (Alpha: disabled by design).

Approved decisions:
* No paid AI provider in Alpha; no vendor SDK in core logic.
* The deterministic core must work fully without any AI API key.
* A Claude Pro/Max subscription is NOT API access — cloud APIs bill
  separately via the provider's own console/account.
* AI observations (when a provider is ever approved) are stored as
  findings with weight 0 and never move the numeric risk score.

This module defines the protocol only. `DisabledProvider` is the sole
implementation in Alpha and honestly reports unavailability.
"""

from __future__ import annotations

from typing import Protocol

from aip.schemas import Finding


class AIProvider(Protocol):
    """Minimal contract future vendor adapters must satisfy."""

    def is_configured(self) -> bool:
        """True only if a real provider + credential are configured."""
        ...

    def analyze(self, text_chunks: list[str]) -> list[Finding]:
        """Return observations; must never return a numeric risk score."""
        ...


class DisabledProvider:
    """Alpha default: AI analysis intentionally unavailable."""

    def is_configured(self) -> bool:
        return False

    def analyze(self, text_chunks: list[str]) -> list[Finding]:
        raise RuntimeError(
            "AI analysis is disabled in Alpha: no provider is configured."
        )
