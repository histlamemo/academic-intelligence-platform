"""Explainable risk scoring — final approved formula (Stage 1 v3 + corrections).

Per category c:
    affected_rate_c = affected_count_c / checked_count_c
    mean_item_severity_points_c = mean over affected units of the unit's
        maximum finding severity (info findings excluded)
    contribution_c = weight_c * affected_rate_c * (mean_item_severity_points_c / 3)

Total:
    Score = 100 * sum(contribution_c) / sum(weights of included categories)

Because affected_count counts DISTINCT checked units, affected_count <=
checked_count, hence contribution_c <= weight_c and the score is
mathematically bounded in [0, 100]. No arbitrary capping is applied.

Evidence gating:
- N (in-scope reference count) < 5            -> insufficient_evidence
- evidence_coverage (min per-category) < 0.60 -> insufficient_evidence
- 0.60 <= coverage < 0.80                     -> low_confidence (score shown, warned)
- coverage >= 0.80                            -> sufficient

The score is an indicator of detected citation/reference/formatting
issues only — never of overall academic quality or scientific validity.
"""

from __future__ import annotations

from collections import defaultdict

from aip.schemas import (
    CategoryStats,
    Finding,
    RiskAssessmentResult,
    RiskFactorResult,
    Severity,
)

# Category weights from the approved scoring config are passed in by the
# caller (snapshotted at computation time); this table only defines which
# categories exist and their measurement unit.
CATEGORY_UNITS: dict[str, str] = {
    "doi_missing": "reference",
    "doi_not_found_or_unverified": "reference",
    "doi_metadata_conflict": "reference",
    "duplicate_reference": "reference",
    "orphan_reference": "reference",
    "unmatched_citation": "citation",
    "apa_reference_format": "reference",
    "apa_document_level": "rule",
}

EVIDENCE_INSUFFICIENT = "insufficient_evidence"
EVIDENCE_LOW_CONFIDENCE = "low_confidence"
EVIDENCE_SUFFICIENT = "sufficient"


def _band(score: float, config: dict) -> str:
    bands = config["bands"]
    if score < bands["low_max_exclusive"]:
        return "low"
    if score <= bands["moderate_max_inclusive"]:
        return "moderate"
    return "high"


def compute_assessment(
    findings: list[Finding],
    category_stats: dict[str, CategoryStats],
    reference_count: int,
    scoring_config: dict,
) -> RiskAssessmentResult:
    """Compute a reproducible risk assessment from stored findings.

    Pure function: same inputs always produce the same result. The caller
    persists the returned object (plus the config snapshot) so the score
    can be recomputed and audited later.
    """
    weights: dict[str, float] = dict(scoring_config["weights"])

    # --- aggregate findings per category ---------------------------------
    # finding_count: absolute count (all severities, incl. info)
    # per-unit max severity: scored findings only (info excluded)
    finding_counts: dict[str, int] = defaultdict(int)
    unit_max_severity: dict[str, dict[str, int]] = defaultdict(dict)
    for f in findings:
        finding_counts[f.category] += 1
        if f.severity is Severity.INFO:
            continue
        key = f.unit_key or f"__finding_{finding_counts[f.category]}"
        current = unit_max_severity[f.category].get(key, 0)
        unit_max_severity[f.category][key] = max(current, f.severity.points)

    factors: list[RiskFactorResult] = []
    coverage_snapshot: dict[str, float | None] = {}
    included_weight_total = 0.0
    total_contribution = 0.0

    for category, weight in weights.items():
        stats = category_stats.get(
            category,
            CategoryStats(unit_type=CATEGORY_UNITS.get(category, "")),
        )
        eligible = stats.eligible_count
        checked = stats.checked_count
        affected = len(unit_max_severity.get(category, {}))
        n_findings = finding_counts.get(category, 0)

        coverage = (checked / eligible) if eligible > 0 else None
        coverage_snapshot[category] = coverage

        maxes = list(unit_max_severity.get(category, {}).values())
        mean_item_severity = (sum(maxes) / len(maxes)) if maxes else None

        if eligible == 0:
            factors.append(
                RiskFactorResult(
                    category=category,
                    unit_type=stats.unit_type or CATEGORY_UNITS.get(category, ""),
                    weight=float(weight),
                    eligible_count=eligible,
                    checked_count=checked,
                    affected_count=affected,
                    finding_count=n_findings,
                    affected_rate=None,
                    mean_item_severity_points=mean_item_severity,
                    coverage=None,
                    contribution=0.0,
                    included_in_score=False,
                    exclusion_reason="no_eligible_items",
                    explanation="Category not applicable: no eligible items.",
                )
            )
            continue

        affected_rate = (affected / checked) if checked > 0 else None
        if checked == 0 or mean_item_severity is None:
            contribution = 0.0
        else:
            contribution = weight * affected_rate * (mean_item_severity / 3.0)

        included_weight_total += float(weight)
        total_contribution += contribution
        factors.append(
            RiskFactorResult(
                category=category,
                unit_type=stats.unit_type or CATEGORY_UNITS.get(category, ""),
                weight=float(weight),
                eligible_count=eligible,
                checked_count=checked,
                affected_count=affected,
                finding_count=n_findings,
                affected_rate=affected_rate,
                mean_item_severity_points=mean_item_severity,
                coverage=coverage,
                contribution=contribution,
                included_in_score=True,
                exclusion_reason=None,
                explanation=(
                    f"{affected} of {checked} checked units affected "
                    f"({n_findings} findings); mean per-unit severity "
                    f"{mean_item_severity if mean_item_severity is not None else 'n/a'}."
                ),
            )
        )

    # --- evidence status --------------------------------------------------
    coverages = [c for c in coverage_snapshot.values() if c is not None]
    evidence_coverage = min(coverages) if coverages else None

    total_score: float | None = None
    presented_band: str | None = None
    if included_weight_total <= 0:
        evidence_status = EVIDENCE_INSUFFICIENT
    else:
        total_score = 100.0 * total_contribution / included_weight_total
        if reference_count < scoring_config["min_references_n"] or (
            evidence_coverage is not None
            and evidence_coverage < scoring_config["min_coverage_low_confidence"]
        ):
            evidence_status = EVIDENCE_INSUFFICIENT
        elif evidence_coverage is not None and (
            evidence_coverage < scoring_config["min_coverage_normal_confidence"]
        ):
            evidence_status = EVIDENCE_LOW_CONFIDENCE
        else:
            evidence_status = EVIDENCE_SUFFICIENT
        if evidence_status != EVIDENCE_INSUFFICIENT:
            presented_band = _band(total_score, scoring_config)

    return RiskAssessmentResult(
        total_score=total_score,
        band=presented_band,
        evidence_status=evidence_status,
        evidence_coverage=evidence_coverage,
        reference_count=reference_count,
        included_weight_total=included_weight_total,
        factors=factors,
        weights_snapshot=weights,
        coverage_snapshot=coverage_snapshot,
    )
