"""Audit orchestration service (Stage 4, Step 5).

One call runs the whole deterministic pipeline for a document:

    references extraction -> citation extraction/matching ->
    DOI verification -> APA audit -> Finding persistence ->
    risk assessment (existing engine, unchanged formula)

Rules preserved end-to-end:
* Reference/Citation rows are document-scoped and built once;
  re-auditing never duplicates them. Manually corrected / excluded
  references and manually verified/rejected citations are never
  overwritten (enforced by the step modules).
* Every run appends a new AnalysisRun with its own Findings and
  RiskAssessment (append-only history).
* Finding categories are exactly the eight SCORING_CONFIG categories.
* Network failures during DOI verification stay distinct from
  confirmed not-found (handled inside verify.py statuses/coverage).
* Evidence text, unit keys, reference ids and page numbers are stored
  on every finding.

Transaction policy: the run row is created and flushed first; all
steps run in one transaction; any exception rolls back the whole run
(no partial findings/assessments) and re-raises.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from aip import models
from aip.audit import apa, citations, references as ref_module, verify
from aip.config import SCORING_CONFIG
from aip.findings import unit_key_for_citation, unit_key_for_reference
from aip.risk.scoring import CATEGORY_UNITS, compute_assessment
from aip.schemas import CategoryStats, Finding, Severity


@dataclass
class AuditResult:
    run_id: int
    document_id: int
    assessment_id: int | None
    total_score: float | None
    band: str | None
    evidence_status: str
    evidence_coverage: float | None
    finding_count: int
    skipped_coverage: list[str] = field(default_factory=list)


def _finding_row(document_id: int, run_id: int, f: Finding) -> models.Finding:
    return models.Finding(
        document_id=document_id,
        analysis_run_id=run_id,
        reference_id=f.reference_id,
        module=f.module,
        category=f.category,
        severity=f.severity.value,
        unit_type=f.unit_type,
        unit_key=f.unit_key,
        evidence_text=f.evidence_text,
        page_number=f.page_number,
        explanation=f.explanation,
        suggestion=f.suggestion,
    )


def _extra_findings(
    document_id: int,
    refs: list[models.Reference],
    cites: list[models.Citation],
    outcomes: dict[int, verify.VerificationOutcome],
) -> list[Finding]:
    """Deterministic non-APA findings in the eight approved categories."""
    findings: list[Finding] = []

    for ref in refs:
        if ref.review_status == models.ReviewStatus.EXCLUDED.value:
            continue
        unit = unit_key_for_reference(ref.id)
        page = ref.page_number
        ev = ref.raw_text

        if not ref.doi_normalized:
            findings.append(Finding(
                module="doi_verification",
                category="doi_missing",
                severity=Severity.LOW,
                explanation="Referansta DOI bulunamadı (kaynak geçersiz sayılmaz).",
                unit_type="reference", unit_key=unit,
                evidence_text=ev, page_number=page, reference_id=ref.id,
            ))
            continue

        outcome = outcomes.get(ref.id)
        if outcome is None:
            continue
        if outcome.is_conflict:
            findings.append(Finding(
                module="doi_verification",
                category="doi_metadata_conflict",
                severity=Severity.HIGH,
                explanation=outcome.outcome_text,
                unit_type="reference", unit_key=unit,
                evidence_text=ev, page_number=page, reference_id=ref.id,
                suggestion="DOI'nin doğru kaynağa ait olduğunu doğrulayın.",
            ))
        elif outcome.status == models.DoiVerificationStatus.CHECKED_NOT_FOUND.value:
            findings.append(Finding(
                module="doi_verification",
                category="doi_not_found_or_unverified",
                severity=Severity.LOW,
                explanation=outcome.outcome_text,
                unit_type="reference", unit_key=unit,
                evidence_text=ev, page_number=page, reference_id=ref.id,
                suggestion="Ek katalog kontrolü veya manuel inceleme yapın.",
            ))
        elif (
            outcome.status == models.DoiVerificationStatus.VERIFIED_MATCH.value
            and outcome.user_state == "partial"
        ):
            findings.append(Finding(
                module="doi_verification",
                category="doi_not_found_or_unverified",
                severity=Severity.LOW,
                explanation=f"Kısmen doğrulanmış kayıt: {outcome.outcome_text}",
                unit_type="reference", unit_key=unit,
                evidence_text=ev, page_number=page, reference_id=ref.id,
                suggestion="Alan uyumsuzluğunu manuel inceleyin.",
            ))
        # not_checked (network): no finding; coverage captures it.

    # Duplicate references (same authors+year+title, or same DOI)
    seen_keys: dict[str, models.Reference] = {}
    for ref in refs:
        if ref.review_status == models.ReviewStatus.EXCLUDED.value:
            continue
        key = None
        if ref.doi_normalized:
            key = f"doi:{ref.doi_normalized}"
        elif ref.authors and ref.year and ref.title:
            key = f"aty:{ref.authors}|{ref.year}|{ref.title.lower()}"
        if key is None:
            continue
        if key in seen_keys:
            findings.append(Finding(
                module="citation_matching",
                category="duplicate_reference",
                severity=Severity.MEDIUM,
                explanation="Aynı kaynak birden fazla kez listelenmiş.",
                unit_type="reference", unit_key=unit_key_for_reference(ref.id),
                evidence_text=ref.raw_text, page_number=ref.page_number,
                reference_id=ref.id,
                suggestion="Tekrarlayan girişi kaldırın.",
            ))
        else:
            seen_keys[key] = ref

    cited_ref_ids = {
        c.reference_id for c in cites
        if c.reference_id is not None
        and c.match_status == models.MatchStatus.MATCHED.value
    }
    manually_verified_ids = {
        c.reference_id for c in cites
        if c.reference_id is not None
        and c.match_status == models.MatchStatus.MANUALLY_VERIFIED.value
    }
    cited_ref_ids |= manually_verified_ids

    for cite in cites:
        unit = unit_key_for_citation(cite.id)
        if cite.match_status == models.MatchStatus.UNMATCHED.value:
            findings.append(Finding(
                module="citation_matching",
                category="unmatched_citation",
                severity=Severity.MEDIUM,
                explanation="Metin içi atıf kaynakçada bulunamadı.",
                unit_type="citation", unit_key=unit,
                evidence_text=cite.cited_text, page_number=cite.page_number,
                reference_id=cite.reference_id,
                suggestion="Kaynağı kaynakçaya ekleyin veya atfı düzeltin.",
            ))

    for ref in refs:
        if ref.review_status == models.ReviewStatus.EXCLUDED.value:
            continue
        if ref.id not in cited_ref_ids:
            findings.append(Finding(
                module="citation_matching",
                category="orphan_reference",
                severity=Severity.LOW,
                explanation="Kaynakça girdisi metin içinde hiç atıflanmamış.",
                unit_type="reference", unit_key=unit_key_for_reference(ref.id),
                evidence_text=ref.raw_text, page_number=ref.page_number,
                reference_id=ref.id,
                suggestion="Girdiyi metinde atıflayın veya kaldırın.",
            ))
    return findings


def _category_stats(
    refs: list[models.Reference],
    cites: list[models.Citation],
    outcomes: dict[int, verify.VerificationOutcome],
    apa_findings: list[Finding],
) -> dict[str, CategoryStats]:
    active_refs = [r for r in refs if r.review_status != models.ReviewStatus.EXCLUDED.value]
    n_refs = len(active_refs)
    doi_refs = [r for r in active_refs if r.doi_normalized]
    doi_checked = sum(
        1 for r in doi_refs
        if (outcomes.get(r.id) is not None
            and outcomes[r.id].status != models.DoiVerificationStatus.NOT_CHECKED.value)
    )
    matched_done = len(cites)

    # Document-level APA eligible rules (fixed rule set size for coverage)
    doc_level_rules = 4  # order, suffix, &-consistency, narrative-&

    return {
        "doi_missing": CategoryStats(unit_type="reference", eligible_count=n_refs, checked_count=n_refs),
        "doi_not_found_or_unverified": CategoryStats(unit_type="reference", eligible_count=len(doi_refs), checked_count=doi_checked),
        "doi_metadata_conflict": CategoryStats(unit_type="reference", eligible_count=len(doi_refs), checked_count=doi_checked),
        "duplicate_reference": CategoryStats(unit_type="reference", eligible_count=n_refs, checked_count=n_refs),
        "orphan_reference": CategoryStats(unit_type="reference", eligible_count=n_refs, checked_count=matched_done and n_refs or 0),
        "unmatched_citation": CategoryStats(unit_type="citation", eligible_count=len(cites), checked_count=len(cites)),
        "apa_reference_format": CategoryStats(unit_type="reference", eligible_count=n_refs, checked_count=n_refs),
        "apa_document_level": CategoryStats(unit_type="rule", eligible_count=doc_level_rules, checked_count=doc_level_rules if refs else 0),
    }


def run_audit(session: Session, document_id: int) -> AuditResult:
    """Run the full audit pipeline for one document in one transaction."""
    run = models.AnalysisRun(
        document_id=document_id,
        run_type="full_audit",
        status="running",
        started_at=datetime.now(timezone.utc),
    )
    session.add(run)
    try:
        session.flush()

        # 1-2) references + citations (idempotent, manual-safe).
        # Use flush-only variants so the whole run stays atomic:
        # extract_and_persist/verify_document commit internally and
        # must not be used here.
        pages = [
            (p.page_number, p.extracted_text)
            for p in session.scalars(
                select(models.DocumentPage)
                .where(models.DocumentPage.document_id == document_id)
                .order_by(models.DocumentPage.page_number)
            ).all()
        ]
        extracted_refs = ref_module.extract_references(pages)
        ref_module.persist_references(session, document_id, extracted_refs)
        citations.persist_citations(session, document_id)
        session.flush()

        refs = session.scalars(
            select(models.Reference).where(models.Reference.document_id == document_id)
        ).all()
        cites = session.scalars(
            select(models.Citation).where(models.Citation.document_id == document_id)
        ).all()

        # 3) DOI verification (cache-first; network != not-found).
        # verify_document commits internally; verify per reference here
        # instead so the run remains a single transaction.
        outcomes: dict[int, verify.VerificationOutcome] = {}
        for ref in refs:
            if ref.review_status == models.ReviewStatus.EXCLUDED.value:
                continue
            outcome = verify.verify_reference(session, ref)
            outcomes[ref.id] = outcome
        session.flush()

        # 4) APA audit (pure)
        apa_findings, coverage = apa.run_apa_audit(refs, cites)
        for f in apa_findings:
            if f.page_number is None and f.reference_id is not None:
                ref = next((r for r in refs if r.id == f.reference_id), None)
                if ref is not None:
                    f.page_number = ref.page_number

        # 5) remaining deterministic findings
        extra = _extra_findings(document_id, refs, cites, outcomes)
        all_findings = apa_findings + extra

        # Category guard: only the eight approved categories may be stored.
        allowed = set(SCORING_CONFIG["weights"].keys())
        for f in all_findings:
            if f.category not in allowed:
                raise ValueError(f"Unapproved finding category: {f.category}")

        # 6) persist findings for this run
        for f in all_findings:
            session.add(_finding_row(document_id, run.id, f))
        session.flush()

        # 7) risk assessment via unchanged engine
        stats = _category_stats(refs, cites, outcomes, apa_findings)
        active_refs = [r for r in refs if r.review_status != models.ReviewStatus.EXCLUDED.value]
        result = compute_assessment(
            findings=all_findings,
            category_stats=stats,
            reference_count=len(active_refs),
            scoring_config=SCORING_CONFIG,
        )

        assessment = None
        if result.total_score is not None:
            assessment = models.RiskAssessment(
                document_id=document_id,
                analysis_run_id=run.id,
                formula_version=SCORING_CONFIG["formula_version"],
                config_version=SCORING_CONFIG["config_version"],
                weights_snapshot=result.weights_snapshot,
                coverage_snapshot=result.coverage_snapshot,
                reference_count=result.reference_count,
                evidence_coverage=result.evidence_coverage,
                evidence_status=result.evidence_status,
                included_weight_total=result.included_weight_total,
                total_score=result.total_score,
                band=result.band,
            )
            session.add(assessment)
            session.flush()
            for factor in result.factors:
                session.add(models.RiskFactor(
                    risk_assessment_id=assessment.id,
                    category=factor.category,
                    unit_type=factor.unit_type,
                    weight=factor.weight,
                    eligible_count=factor.eligible_count,
                    checked_count=factor.checked_count,
                    affected_count=factor.affected_count,
                    finding_count=factor.finding_count,
                    affected_rate=factor.affected_rate,
                    mean_item_severity_points=factor.mean_item_severity_points,
                    coverage=factor.coverage,
                    contribution=factor.contribution,
                    included_in_score=1 if factor.included_in_score else 0,
                    exclusion_reason=factor.exclusion_reason,
                    explanation=factor.explanation,
                ))

        run.status = "complete"
        run.finished_at = datetime.now(timezone.utc)
        session.commit()

        return AuditResult(
            run_id=run.id,
            document_id=document_id,
            assessment_id=assessment.id if assessment else None,
            total_score=result.total_score,
            band=result.band,
            evidence_status=result.evidence_status,
            evidence_coverage=result.evidence_coverage,
            finding_count=len(all_findings),
            skipped_coverage=list(coverage.skipped),
        )
    except Exception:
        session.rollback()
        raise
