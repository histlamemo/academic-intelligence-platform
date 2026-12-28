"""Shared Pydantic schemas and the common Finding contract.

Every analysis module produces Finding objects; the risk engine reads
findings only. Modules never call each other and never compute scores.
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class Severity(str, Enum):
    INFO = "info"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"

    @property
    def points(self) -> int:
        return {"info": 0, "low": 1, "medium": 2, "high": 3}[self.value]


class Finding(BaseModel):
    """Common output contract for all analysis modules."""

    module: str
    category: str
    severity: Severity
    explanation: str
    # Unit identification for per-unit severity aggregation.
    unit_type: str | None = None  # e.g. "reference", "citation", "rule"
    unit_key: str | None = None  # stable key, e.g. "ref:42", "cite:7"
    # Evidence snapshot (verbatim text + page where it was observed).
    evidence_text: str = ""
    page_number: int | None = None
    suggestion: str | None = None
    reference_id: int | None = None


class CategoryStats(BaseModel):
    """Category population counts supplied by the calling module.

    The risk engine trusts these counts; the modules that perform the
    checks are responsible for counting eligible/checked units.
    """

    unit_type: str = ""
    eligible_count: int = Field(default=0, ge=0)
    checked_count: int = Field(default=0, ge=0)


class RiskFactorResult(BaseModel):
    category: str
    unit_type: str
    weight: float
    eligible_count: int
    checked_count: int
    affected_count: int
    finding_count: int
    affected_rate: float | None
    mean_item_severity_points: float | None
    coverage: float | None
    contribution: float
    included_in_score: bool
    exclusion_reason: str | None = None
    explanation: str = ""


class RiskAssessmentResult(BaseModel):
    total_score: float | None
    band: str | None  # "low" | "moderate" | "high" | null when not presentable
    evidence_status: str  # "sufficient" | "low_confidence" | "insufficient_evidence"
    evidence_coverage: float | None
    reference_count: int
    included_weight_total: float
    factors: list[RiskFactorResult]
    weights_snapshot: dict
    coverage_snapshot: dict
