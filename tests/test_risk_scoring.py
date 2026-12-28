"""Risk formula unit tests — approved Stage 1 scenarios + edge cases."""

from __future__ import annotations

import pytest

from aip.config import SCORING_CONFIG
from aip.risk.scoring import compute_assessment
from aip.schemas import CategoryStats, Finding, Severity


def finding(category, severity, unit_key, module="audit"):
    return Finding(
        module=module,
        category=category,
        severity=severity,
        explanation="test",
        unit_type="reference",
        unit_key=unit_key,
    )


def stats(eligible, checked, unit="reference"):
    return CategoryStats(unit_type=unit, eligible_count=eligible, checked_count=checked)


def factor(result, category):
    return next(f for f in result.factors if f.category == category)


# --- Worked example 1: equal rates, different absolute counts --------------

def test_example1_equal_rates_equal_scores():
    cfg = {"weights": {"doi_metadata_conflict": 3}, **{k: SCORING_CONFIG[k] for k in
           ("bands", "min_references_n", "min_coverage_low_confidence", "min_coverage_normal_confidence")}}
    stats_a = {"doi_metadata_conflict": stats(20, 20)}
    stats_b = {"doi_metadata_conflict": stats(100, 100)}
    f_a = [finding("doi_metadata_conflict", Severity.HIGH, f"ref:{i}") for i in range(2)]
    f_b = [finding("doi_metadata_conflict", Severity.HIGH, f"ref:{i}") for i in range(10)]
    ra = compute_assessment(f_a, stats_a, 20, cfg)
    rb = compute_assessment(f_b, stats_b, 100, cfg)
    assert ra.total_score == pytest.approx(10.0)
    assert rb.total_score == pytest.approx(10.0)
    assert factor(ra, "doi_metadata_conflict").finding_count == 2
    assert factor(rb, "doi_metadata_conflict").finding_count == 10


# --- Worked example 2: multiple findings per unit ---------------------------

def test_example2_multiple_findings_one_unit():
    cfg = {"weights": {"doi_missing": 1, "apa_reference_format": 1, "unmatched_citation": 2},
           **{k: SCORING_CONFIG[k] for k in ("bands", "min_references_n", "min_coverage_low_confidence", "min_coverage_normal_confidence")}}
    stats_map = {
        "doi_missing": stats(10, 10),
        "apa_reference_format": stats(10, 10),
        "unmatched_citation": stats(50, 50, unit="citation"),
    }
    findings = (
        [finding("doi_missing", Severity.LOW, f"ref:{i}") for i in range(2)]
        + [finding("apa_reference_format", Severity.LOW, f"ref:{i}")
           for i in (0, 0, 0, 1, 1, 1)]  # 6 findings, 2 distinct units
        + [finding("unmatched_citation", Severity.MEDIUM, f"cite:{i}", ) for i in range(5)]
    )
    for f in findings:
        if f.category == "unmatched_citation":
            f.unit_type = "citation"
    result = compute_assessment(findings, stats_map, 10, cfg)
    assert factor(result, "apa_reference_format").finding_count == 6
    assert factor(result, "apa_reference_format").affected_count == 2
    assert result.total_score == pytest.approx(6.6667, abs=1e-3)


# --- Worked example 3: checked-not-found vs not-checked ---------------------

def test_example3_insufficient_coverage_suppresses_band():
    cfg = {"weights": {"doi_missing": 1, "doi_not_found_or_unverified": 1},
           **{k: SCORING_CONFIG[k] for k in ("bands", "min_references_n", "min_coverage_low_confidence", "min_coverage_normal_confidence")}}
    stats_map = {
        "doi_missing": stats(8, 8),
        "doi_not_found_or_unverified": stats(4, 1),
    }
    findings = (
        [finding("doi_missing", Severity.LOW, f"ref:{i}") for i in range(4)]
        + [finding("doi_not_found_or_unverified", Severity.LOW, "ref:4")]
    )
    result = compute_assessment(findings, stats_map, 8, cfg)
    assert result.total_score == pytest.approx(25.0)
    assert result.evidence_status == "insufficient_evidence"
    assert result.band is None


# --- Per-unit maximum severity (Stage 2 clarification) ----------------------

def test_mean_item_severity_uses_per_unit_max():
    cfg = dict(SCORING_CONFIG)
    # ref:1 has LOW and HIGH findings -> unit max 3. ref:2 has LOW -> 1.
    findings = [
        finding("apa_reference_format", Severity.LOW, "ref:1"),
        finding("apa_reference_format", Severity.HIGH, "ref:1"),
        finding("apa_reference_format", Severity.LOW, "ref:1"),
        finding("apa_reference_format", Severity.LOW, "ref:2"),
    ]
    stats_map = {c: stats(10, 10) for c in cfg["weights"]}
    result = compute_assessment(findings, stats_map, 10, cfg)
    f = factor(result, "apa_reference_format")
    assert f.finding_count == 4
    assert f.affected_count == 2
    # mean of per-unit maxima = (3 + 1) / 2 = 2.0 (not mean over findings)
    assert f.mean_item_severity_points == pytest.approx(2.0)


def test_info_findings_excluded_from_severity():
    cfg = dict(SCORING_CONFIG)
    findings = [finding("apa_reference_format", Severity.INFO, "ref:1")]
    stats_map = {c: stats(10, 10) for c in cfg["weights"]}
    result = compute_assessment(findings, stats_map, 10, cfg)
    f = factor(result, "apa_reference_format")
    assert f.finding_count == 1
    assert f.affected_count == 0
    assert f.mean_item_severity_points is None
    assert f.contribution == 0.0


# --- Bounds -----------------------------------------------------------------

def test_score_bounds_zero_and_hundred():
    cfg = dict(SCORING_CONFIG)
    stats_map = {c: stats(5, 5) for c in cfg["weights"]}
    clean = compute_assessment([], stats_map, 5, cfg)
    assert clean.total_score == 0.0

    max_findings = []
    for cat in cfg["weights"]:
        max_findings += [
            finding(cat, Severity.HIGH, f"ref:{i}") for i in range(5)
        ]
    worst = compute_assessment(max_findings, stats_map, 5, cfg)
    assert worst.total_score == pytest.approx(100.0)
    assert worst.total_score <= 100.0
    for f in worst.factors:
        if f.included_in_score:
            assert f.contribution <= f.weight


# --- Edge cases -------------------------------------------------------------

def test_zero_eligible_excludes_and_renormalizes():
    cfg = dict(SCORING_CONFIG)
    stats_map = {c: stats(5, 5) for c in cfg["weights"]}
    stats_map["doi_missing"] = stats(0, 0)
    result = compute_assessment([], stats_map, 5, cfg)
    assert factor(result, "doi_missing").included_in_score is False
    assert result.included_weight_total == sum(cfg["weights"].values()) - 1


def test_zero_checked_gives_zero_coverage_not_error():
    cfg = dict(SCORING_CONFIG)
    stats_map = {c: stats(5, 5) for c in cfg["weights"]}
    stats_map["doi_metadata_conflict"] = stats(5, 0)
    result = compute_assessment([], stats_map, 5, cfg)
    f = factor(result, "doi_metadata_conflict")
    assert f.coverage == 0.0
    assert f.affected_rate is None
    assert result.evidence_status == "insufficient_evidence"
    assert result.band is None


def test_min_references_blocks_band():
    cfg = dict(SCORING_CONFIG)
    stats_map = {c: stats(4, 4) for c in cfg["weights"]}
    result = compute_assessment([], stats_map, 4, cfg)
    assert result.evidence_status == "insufficient_evidence"
    assert result.band is None


def test_low_confidence_band_between_thresholds():
    cfg = dict(SCORING_CONFIG)
    # checked 7 of 10 eligible per category -> coverage 0.70 (low confidence)
    stats_map = {c: stats(10, 7) for c in cfg["weights"]}
    result = compute_assessment([], stats_map, 10, cfg)
    assert result.evidence_coverage == pytest.approx(0.70)
    assert result.evidence_status == "low_confidence"
    assert result.band == "low"


def test_reproducibility_same_inputs_same_outputs():
    cfg = dict(SCORING_CONFIG)
    stats_map = {c: stats(10, 9) for c in cfg["weights"]}
    findings = [finding("unmatched_citation", Severity.MEDIUM, f"cite:{i}") for i in range(3)]
    r1 = compute_assessment(findings, stats_map, 10, cfg)
    r2 = compute_assessment(findings, stats_map, 10, cfg)
    assert r1 == r2


def test_band_thresholds():
    cfg = dict(SCORING_CONFIG)
    stats_map = {c: stats(10, 10) for c in cfg["weights"]}
    clean = compute_assessment([], stats_map, 10, cfg)
    assert clean.band == "low"
