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


DOC_PLACEHOLDER_LABEL = "Bir doküman seçin…"
_DOC_PLACEHOLDER = DOC_PLACEHOLDER_LABEL  # backward-compatible alias


def pick_document(session: Session, key: str = "audit_document") -> models.Document | None:
    """Explicit-selection picker — single source of truth (Phase 3 rule).

    Widget values are the exact option labels ("filename (#id)"), mapped
    back to documents by an exact label->document dict built from stable
    IDs in the same render. The placeholder label is never a valid
    document. State is initialized once; a stale/deleted selection
    resets to the placeholder and shows the empty state — never stale
    data from another document. Nothing is auto-selected.

    NOTE: no format_func is used. AppTest exposes formatted labels as
    option values, so raw-ID options + format_func made programmatic
    selection (tests) write values the widget then discarded.
    """
    documents = list_documents(session)
    if not documents:
        st.session_state[key] = DOC_PLACEHOLDER_LABEL
        st.info(
            "Henüz doküman yok. Önce 'Dokümanlar' sayfasından bir PDF yükleyin."
        )
        return None

    # Display labels are filename-only (owner UAT: no #id suffix).
    # Uniqueness within this render is preserved by the dict keyed on
    # the label; if two uploads share a filename, the later one wins
    # the label slot — acceptable for a local single-user picker.
    by_label = {d.filename: d for d in documents}
    options = [DOC_PLACEHOLDER_LABEL, *by_label.keys()]

    if key not in st.session_state or st.session_state[key] not in options:
        # Initial state, or stale/deleted selection: reset to placeholder.
        st.session_state[key] = DOC_PLACEHOLDER_LABEL

    chosen_label = st.selectbox(
        "Doküman seçin",
        options,
        key=key,
    )
    if chosen_label == DOC_PLACEHOLDER_LABEL or chosen_label not in by_label:
        from pages._theme import empty_state

        empty_state(
            "Analize başlamak için bir doküman seçin.",
            "Seçim yaptıktan sonra kaynakça, atıflar ve bulgular burada görünecektir.",
        )
        return None
    return by_label[chosen_label]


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
    by_label = {
        f"Denetim #{r.id} — {r.finished_at.strftime('%d.%m.%Y %H:%M') if r.finished_at else 'tarihsiz'}": r
        for r in runs
    }
    if key not in st.session_state or st.session_state[key] not in by_label:
        # Stale run selection (e.g. switched documents): reset to latest.
        st.session_state[key] = next(iter(by_label))
    chosen_label = st.selectbox(
        "Denetim seçin",
        list(by_label.keys()),
        key=key,
    )
    return by_label[chosen_label]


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
