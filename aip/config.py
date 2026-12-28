"""Application configuration.

Paths are resolved relative to the project root (parent of this package).
Secrets come from environment variables only; nothing is hardcoded.
The scoring configuration below is the approved Stage 1 heuristic set,
stored as a single versioned dict so that every risk assessment can
snapshot the exact parameters it was computed with.
"""

from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
DATABASE_PATH = DATA_DIR / "aip.db"


def database_url() -> str:
    """Return the SQLite SQLAlchemy URL, honouring AIP_DATABASE_URL."""
    override = os.environ.get("AIP_DATABASE_URL")
    if override:
        return override
    return f"sqlite:///{DATABASE_PATH.as_posix()}"


def validate_config() -> list[str]:
    """Validate optional configuration; returns human-readable issues.

    Empty list means the (optional-key) configuration is usable as-is.
    Cross-checks the scoring config shape so a corrupted edit fails
    fast instead of producing wrong scores later. Never returns
    secret values.
    """
    issues: list[str] = []
    cfg = SCORING_CONFIG
    weights = cfg.get("weights") or {}
    if not weights:
        issues.append("SCORING_CONFIG.weights boş.")
    expected = {
        "doi_metadata_conflict",
        "duplicate_reference",
        "unmatched_citation",
        "orphan_reference",
        "doi_missing",
        "doi_not_found_or_unverified",
        "apa_reference_format",
        "apa_document_level",
    }
    missing = expected - set(weights)
    if missing:
        issues.append(f"SCORING_CONFIG.weights eksik kategoriler: {sorted(missing)}")
    for name, value in weights.items():
        if not isinstance(value, (int, float)) or value < 0:
            issues.append(f"Ağırlık geçersiz: {name}")
    if cfg.get("min_references_n", 0) < 1:
        issues.append("min_references_n en az 1 olmalı.")
    low = cfg.get("min_coverage_low_confidence", 0)
    high = cfg.get("min_coverage_normal_confidence", 0)
    if not (0 < low <= high <= 1):
        issues.append("Kapsama eşikleri (0,1] aralığında ve sıralı olmalı.")
    mailto = crossref_mailto()
    if mailto and "@" not in mailto:
        issues.append("CROSSREF_MAILTO e-posta biçiminde görünmüyor.")
    return issues


def openalex_api_key() -> str | None:
    return os.environ.get("OPENALEX_API_KEY") or None


def crossref_mailto() -> str | None:
    return os.environ.get("CROSSREF_MAILTO") or None


# ---------------------------------------------------------------------------
# Risk scoring configuration (approved Stage 1 heuristic parameters)
# ---------------------------------------------------------------------------
# These weights, bands and evidence thresholds are initial configurable
# heuristics, NOT scientifically validated universal standards. They are
# versioned so historical assessments remain reproducible.
SCORING_CONFIG: dict = {
    "config_version": "scoring-v1",
    "formula_version": "risk-formula-v2",
    # Category weights. AI observations have weight 0 (excluded from score).
    "weights": {
        "doi_metadata_conflict": 3,
        "duplicate_reference": 2,
        "unmatched_citation": 2,
        "orphan_reference": 1,
        "doi_missing": 1,
        "doi_not_found_or_unverified": 1,
        "apa_reference_format": 1,
        "apa_document_level": 1,
    },
    # Score bands (only meaningful when evidence is sufficient).
    "bands": {"low_max_exclusive": 25, "moderate_max_inclusive": 50},
    # Evidence requirements.
    "min_references_n": 5,
    "min_coverage_low_confidence": 0.60,
    "min_coverage_normal_confidence": 0.80,
}
