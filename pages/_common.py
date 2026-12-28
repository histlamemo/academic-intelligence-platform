"""Shared helpers for audit-related pages (internal; not a navigation page).

The UI layer contains no audit logic: it reads persisted rows, calls the
existing audit service for runs, and uses existing manual-decision helpers
for user corrections. Protection rules live in the audit modules.
"""

from __future__ import annotations

import streamlit as st
from sqlalchemy import select
from sqlalchemy.orm import Session

from aip import db as aip_db
from aip import models


def session_scope() -> Session:
    """Open a session (caller closes) and ensure tables exist."""
    aip_db.init_db()
    return aip_db.get_session_factory()()


from contextlib import contextmanager


@contextmanager
def managed_session():
    """Session context manager: always closes (rollback on error)."""
    session = session_scope()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def list_documents(session: Session) -> list[models.Document]:
    return session.scalars(
        select(models.Document).order_by(models.Document.uploaded_at.desc())
    ).all()


def pick_document(session: Session, key: str = "audit_document") -> models.Document | None:
    """Document picker shared by audit pages. Returns None on empty DB."""
    documents = list_documents(session)
    if not documents:
        st.info(
            "Henüz doküman yok. Önce 'Doküman Analizi' sayfasından bir PDF yükleyin."
        )
        return None
    labels = {d.id: f"{d.filename} (#{d.id})" for d in documents}
    chosen_id = st.selectbox(
        "Doküman seçin", list(labels.keys()), format_func=lambda i: labels[i], key=key
    )
    return next(d for d in documents if d.id == chosen_id)


def latest_run(session: Session, document_id: int) -> models.AnalysisRun | None:
    return session.scalar(
        select(models.AnalysisRun)
        .where(
            models.AnalysisRun.document_id == document_id,
            models.AnalysisRun.status == "complete",
        )
        .order_by(models.AnalysisRun.id.desc())
    )


def completed_runs(
    session: Session, document_id: int
) -> list[models.AnalysisRun]:
    return session.scalars(
        select(models.AnalysisRun)
        .where(
            models.AnalysisRun.document_id == document_id,
            models.AnalysisRun.status == "complete",
        )
        .order_by(models.AnalysisRun.id.desc())
    ).all()


def pick_run(
    session: Session, document_id: int, key: str
) -> models.AnalysisRun | None:
    """Run picker for APA/Risk pages: defaults to the latest run,
    older completed runs remain selectable for comparison."""
    runs = completed_runs(session, document_id)
    if not runs:
        return None
    labels = {
        r.id: f"Denetim #{r.id} — {r.finished_at.strftime('%d.%m.%Y %H:%M') if r.finished_at else 'tarihsiz'}"
        for r in runs
    }
    chosen_id = st.selectbox(
        "Denetim seçin",
        list(labels.keys()),
        format_func=lambda i: labels[i],
        key=key,
    )
    return next(r for r in runs if r.id == chosen_id)


def latest_assessment(
    session: Session, document_id: int
) -> models.RiskAssessment | None:
    return session.scalar(
        select(models.RiskAssessment)
        .where(models.RiskAssessment.document_id == document_id)
        .order_by(models.RiskAssessment.id.desc())
    )


STATUS_LABELS_TR = {
    "verified_match": "Doğrulanmış",
    "checked_not_found": "Doğrulanamadı (kayıt bulunamadı)",
    "not_checked": "Doğrulanamadı (kontrol tamamlanmadı)",
    "not_applicable": "DOI yok",
    "manually_reviewed": "Manuel incelendi",
}

REVIEW_LABELS_TR = {
    "auto_extracted": "Otomatik çıkarıldı",
    "manually_corrected": "Manuel düzeltildi",
    "manually_confirmed": "Manuel onaylandı",
    "uncertain": "Belirsiz — inceleme önerilir",
    "excluded": "Kapsam dışı bırakıldı",
}

MATCH_LABELS_TR = {
    "matched": "Eşleşti",
    "uncertain": "Belirsiz — aday seçimi gerekli",
    "unmatched": "Eşleşme yok",
    "manually_verified": "Manuel doğrulandı",
    "manually_rejected": "Manuel reddedildi",
}
