"""Analiz Geçmişi sayfası — gerçek, salt-okunur denetim listesi."""

import streamlit as st
from sqlalchemy import select

from aip import models
from pages._common import session_scope
from pages._theme import fmt_score_of_100

BAND_LABELS_TR = {"low": "Düşük", "moderate": "Orta", "high": "Yüksek"}


def render() -> None:
    st.markdown("# Analiz Geçmişi")
    st.caption("Geçmiş dokümanlar, denetim çalıştırmaları ve değerlendirmeler.")

    session = session_scope()
    try:
        runs = session.scalars(
            select(models.AnalysisRun)
            .order_by(models.AnalysisRun.id.desc())
            .limit(50)
        ).all()

        documents = {
            d.id: d.filename
            for d in session.scalars(select(models.Document)).all()
        }
        assessments = {
            a.analysis_run_id: a
            for a in session.scalars(select(models.RiskAssessment)).all()
        }

        if not runs:
            st.info(
                "Henüz denetim kaydı yok. 'Doküman Analizi' sayfasından bir PDF "
                "yükleyip denetim başlattığınızda kayıtlar burada görünecektir."
            )
            return

        rows = []
        for run in runs:
            assessment = assessments.get(run.id)
            rows.append(
                {
                    "Denetim #": run.id,
                    "Doküman": documents.get(run.document_id, "—"),
                    "Durum": "Tamamlandı" if run.status == "complete" else "Başarısız",
                    "Puan": fmt_score_of_100(assessment.total_score) if assessment else "—",
                    "Grup": BAND_LABELS_TR.get(assessment.band or "", "—") if assessment else "—",
                    "Bitiş": run.finished_at.strftime("%d.%m.%Y %H:%M") if run.finished_at else "—",
                }
            )
        st.dataframe(rows, width="stretch", hide_index=True)
    finally:
        session.close()


# Entry point for direct script execution (streamlit run / AppTest).
if __name__ == "__main__":
    render()
