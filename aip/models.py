"""SQLAlchemy models — final Stage 1 (v3) entity list.

Design rules implemented here:
* documents.sha256 is unique — re-uploading the same file is idempotent.
* analysis_runs / findings / risk_assessments are append-only:
  a new run inserts new rows, nothing is updated or deleted in place.
* literature_results is a global, document-independent cache and is
  NEVER cascade-deleted with a document; only link rows cascade.
* references.original_extracted_text is never overwritten by review;
  corrections live in the parsed fields alongside it.
* findings.evidence_text is a verbatim snapshot taken at creation time.
"""

from __future__ import annotations

import enum
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class DocumentStatus(str, enum.Enum):
    READY = "ready"
    SCANNED_OR_IMAGE_ONLY = "scanned_or_image_only"
    FAILED = "failed"


class ReviewStatus(str, enum.Enum):
    AUTO_EXTRACTED = "auto_extracted"
    MANUALLY_CORRECTED = "manually_corrected"
    MANUALLY_CONFIRMED = "manually_confirmed"
    UNCERTAIN = "uncertain"
    EXCLUDED = "excluded"


class DoiVerificationStatus(str, enum.Enum):
    NOT_APPLICABLE = "not_applicable"
    VERIFIED_MATCH = "verified_match"
    CHECKED_NOT_FOUND = "checked_not_found"
    NOT_CHECKED = "not_checked"
    MANUALLY_REVIEWED = "manually_reviewed"


class MatchStatus(str, enum.Enum):
    MATCHED = "matched"
    UNCERTAIN = "uncertain"
    UNMATCHED = "unmatched"
    MANUALLY_VERIFIED = "manually_verified"
    MANUALLY_REJECTED = "manually_rejected"


class Base(DeclarativeBase):
    pass


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    filename: Mapped[str] = mapped_column(String(512), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    page_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=DocumentStatus.FAILED.value
    )
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )

    pages: Mapped[list["DocumentPage"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )
    references: Mapped[list["Reference"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )
    citations: Mapped[list["Citation"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )
    analysis_runs: Mapped[list["AnalysisRun"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )
    findings: Mapped[list["Finding"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )
    risk_assessments: Mapped[list["RiskAssessment"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )
    literature_links: Mapped[list["DocumentLiteratureLink"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )


class DocumentPage(Base):
    __tablename__ = "document_pages"
    __table_args__ = (UniqueConstraint("document_id", "page_number"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    extracted_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    character_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    document: Mapped["Document"] = relationship(back_populates="pages")


class LiteratureResult(Base):
    """Global OpenAlex/Crossref cache. Independent of any document."""

    __tablename__ = "literature_results"
    __table_args__ = (UniqueConstraint("source", "external_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    external_id: Mapped[str] = mapped_column(String(256), nullable=False, index=True)
    doi_normalized: Mapped[str | None] = mapped_column(String(256), nullable=True, index=True)
    title: Mapped[str | None] = mapped_column(Text, nullable=True)
    authors: Mapped[list | None] = mapped_column(JSON, nullable=True)
    year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    venue: Mapped[str | None] = mapped_column(String(512), nullable=True)
    raw_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )

    document_links: Mapped[list["DocumentLiteratureLink"]] = relationship(
        back_populates="literature_result", cascade="all, delete-orphan"
    )
    verified_references: Mapped[list["Reference"]] = relationship(
        back_populates="literature_result"
    )


class DocumentLiteratureLink(Base):
    __tablename__ = "document_literature_links"
    __table_args__ = (
        UniqueConstraint("document_id", "literature_result_id", "relation_type"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    literature_result_id: Mapped[int] = mapped_column(
        ForeignKey("literature_results.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    relation_type: Mapped[str] = mapped_column(String(32), nullable=False)

    document: Mapped["Document"] = relationship(back_populates="literature_links")
    literature_result: Mapped["LiteratureResult"] = relationship(
        back_populates="document_links"
    )


class Reference(Base):
    __tablename__ = "references"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    original_extracted_text: Mapped[str] = mapped_column(Text, nullable=False)
    authors: Mapped[str | None] = mapped_column(Text, nullable=True)
    year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    title: Mapped[str | None] = mapped_column(Text, nullable=True)
    doi_normalized: Mapped[str | None] = mapped_column(String(256), nullable=True)
    doi_verification_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=DoiVerificationStatus.NOT_CHECKED.value
    )
    doi_verification_method: Mapped[str | None] = mapped_column(String(32), nullable=True)
    doi_verification_outcome: Mapped[str | None] = mapped_column(Text, nullable=True)
    parse_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Stage 4 (approved): source page where this entry starts, for evidence
    # traceability. Nullable: unknown for legacy rows / unlocated entries.
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    review_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=ReviewStatus.AUTO_EXTRACTED.value
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    literature_result_id: Mapped[int | None] = mapped_column(
        ForeignKey("literature_results.id", ondelete="SET NULL"), nullable=True
    )

    document: Mapped["Document"] = relationship(back_populates="references")
    literature_result: Mapped["LiteratureResult | None"] = relationship(
        back_populates="verified_references"
    )
    citations: Mapped[list["Citation"]] = relationship(
        back_populates="reference", cascade="all, delete-orphan"
    )
    findings: Mapped[list["Finding"]] = relationship(back_populates="reference")


class Citation(Base):
    __tablename__ = "citations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reference_id: Mapped[int | None] = mapped_column(
        ForeignKey("references.id", ondelete="CASCADE"), nullable=True, index=True
    )
    cited_text: Mapped[str] = mapped_column(Text, nullable=False)
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    match_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=MatchStatus.UNMATCHED.value
    )
    match_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    match_method: Mapped[str | None] = mapped_column(String(32), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    document: Mapped["Document"] = relationship(back_populates="citations")
    reference: Mapped["Reference | None"] = relationship(back_populates="citations")
    candidates: Mapped[list["CitationMatchCandidate"]] = relationship(
        back_populates="citation", cascade="all, delete-orphan"
    )


class CitationMatchCandidate(Base):
    __tablename__ = "citation_match_candidates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    citation_id: Mapped[int] = mapped_column(
        ForeignKey("citations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reference_id: Mapped[int] = mapped_column(
        ForeignKey("references.id", ondelete="CASCADE"), nullable=False, index=True
    )
    score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    method: Mapped[str] = mapped_column(String(32), nullable=False, default="author_year")

    citation: Mapped["Citation"] = relationship(back_populates="candidates")
    reference: Mapped["Reference"] = relationship()


class AnalysisRun(Base):
    """Append-only. One row per analysis execution."""

    __tablename__ = "analysis_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    run_type: Mapped[str] = mapped_column(String(64), nullable=False)
    provider: Mapped[str | None] = mapped_column(String(64), nullable=True)
    model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    prompt_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    app_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="running")
    error: Mapped[str | None] = mapped_column(Text, nullable=True)

    document: Mapped["Document"] = relationship(back_populates="analysis_runs")
    findings: Mapped[list["Finding"]] = relationship(
        back_populates="analysis_run", cascade="all, delete-orphan"
    )
    risk_assessments: Mapped[list["RiskAssessment"]] = relationship(
        back_populates="analysis_run", cascade="all, delete-orphan"
    )


class Finding(Base):
    __tablename__ = "findings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    analysis_run_id: Mapped[int] = mapped_column(
        ForeignKey("analysis_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reference_id: Mapped[int | None] = mapped_column(
        ForeignKey("references.id", ondelete="SET NULL"), nullable=True, index=True
    )
    module: Mapped[str] = mapped_column(String(64), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    unit_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    unit_key: Mapped[str | None] = mapped_column(String(256), nullable=True)
    evidence_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    suggestion: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )

    document: Mapped["Document"] = relationship(back_populates="findings")
    analysis_run: Mapped["AnalysisRun"] = relationship(back_populates="findings")
    reference: Mapped["Reference | None"] = relationship(back_populates="findings")


class RiskAssessment(Base):
    """Append-only. Stores the full snapshot needed for reproducibility."""

    __tablename__ = "risk_assessments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    analysis_run_id: Mapped[int] = mapped_column(
        ForeignKey("analysis_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    formula_version: Mapped[str] = mapped_column(String(64), nullable=False)
    config_version: Mapped[str] = mapped_column(String(64), nullable=False)
    weights_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    coverage_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    reference_count: Mapped[int] = mapped_column(Integer, nullable=False)
    evidence_coverage: Mapped[float | None] = mapped_column(Float, nullable=True)
    evidence_status: Mapped[str] = mapped_column(String(32), nullable=False)
    included_weight_total: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    total_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    band: Mapped[str | None] = mapped_column(String(32), nullable=True)
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )

    document: Mapped["Document"] = relationship(back_populates="risk_assessments")
    analysis_run: Mapped["AnalysisRun"] = relationship(back_populates="risk_assessments")
    factors: Mapped[list["RiskFactor"]] = relationship(
        back_populates="assessment", cascade="all, delete-orphan"
    )


class RiskFactor(Base):
    __tablename__ = "risk_factors"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    risk_assessment_id: Mapped[int] = mapped_column(
        ForeignKey("risk_assessments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    unit_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    weight: Mapped[float] = mapped_column(Float, nullable=False)
    eligible_count: Mapped[int] = mapped_column(Integer, nullable=False)
    checked_count: Mapped[int] = mapped_column(Integer, nullable=False)
    affected_count: Mapped[int] = mapped_column(Integer, nullable=False)
    finding_count: Mapped[int] = mapped_column(Integer, nullable=False)
    affected_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    mean_item_severity_points: Mapped[float | None] = mapped_column(Float, nullable=True)
    coverage: Mapped[float | None] = mapped_column(Float, nullable=True)
    contribution: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    included_in_score: Mapped[bool] = mapped_column(Integer, nullable=False, default=1)
    exclusion_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")

    assessment: Mapped["RiskAssessment"] = relationship(back_populates="factors")
