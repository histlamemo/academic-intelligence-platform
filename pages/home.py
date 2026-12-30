"""Dashboard (Ana Sayfa) — real metrics and quick actions.

All numbers come from live database queries; nothing is fabricated.
"""

import streamlit as st
from sqlalchemy import func, select

from aip import models
from pages._common import session_scope
from pages._theme import fmt_score


def render() -> None:
    st.markdown("# Genel Bakış")
    st.caption(
        "Akademik doküman denetimi çalışma alanınız. "
        "Sayılar kayıtlı gerçek verilerdir."
    )

    session = session_scope()
    try:
        doc_count = int(session.scalar(select(func.count(models.Document.id))) or 0)
        ref_count = int(session.scalar(select(func.count(models.Reference.id))) or 0)
        run_count = int(
            session.scalar(
                select(func.count(models.AnalysisRun.id)).where(
                    models.AnalysisRun.status == "complete"
                )
            )
            or 0
        )
        awaiting = int(
            session.scalar(
                select(
                    func.count(models.Document.id)
                ).where(
                    ~select(models.AnalysisRun.document_id)
                    .where(models.AnalysisRun.status == "complete")
                    .exists()
                    .correlate(models.Document)
                )
            )
            or 0
        )
        latest = session.scalar(
            select(models.RiskAssessment).order_by(models.RiskAssessment.id.desc())
        )
        recent_runs = session.scalars(
            select(models.AnalysisRun)
            .where(models.AnalysisRun.status == "complete")
            .order_by(models.AnalysisRun.id.desc())
            .limit(5)
        ).all()
        documents = {
            d.id: d.filename
            for d in session.scalars(select(models.Document)).all()
        }
        assessments = {
            a.analysis_run_id: a
            for a in session.scalars(select(models.RiskAssessment)).all()
        }

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Doküman", doc_count)
        c2.metric("Kaynakça Girdisi", ref_count)
        c3.metric("Tamamlanan Denetim", run_count)
        c4.metric("Analiz Bekleyen", awaiting)

        st.markdown("### Hızlı İşlemler")
        q1, q2, q3 = st.columns(3)
        q1.markdown(
            "**Yeni analiz başlatmak için** bir PDF yükleyin; "
            "yapı, atıflar ve risk tek akışta değerlendirilir."
        )
        q2.markdown(
            "**Referanslarınızı denetleyin:** eşleşmeler, DOI durumu ve "
            "eksik alanlar tek ekranda."
        )
        q3.markdown(
            "**Literatürü keşfedin:** OpenAlex üzerinden ilgili yayınları "
            "tarayın ve önbelleğe alın."
        )

        # NOTE (owner UAT): "Son Denetimler" and "Son Değerlendirme" blocks
        # were removed by owner request (redundant with Risk page history).
        # Only the metric cards + quick actions remain.
        if latest is None:
            st.info(
                "Henüz risk değerlendirmesi yok. 'Dokümanlar' sayfasından PDF "
                "yükleyip denetim başlattığınızda özet burada görünecektir."
            )
        else:
            from pages._theme import fmt_score_of_100

            st.caption(
                f"Son değerlendirme: {fmt_score_of_100(latest.total_score)} · "
                f"{latest.reference_count} kaynakça · "
                f"kapsama {latest.evidence_coverage:.2f}"
                if latest.evidence_coverage is not None
                else f"Son değerlendirme: {fmt_score_of_100(latest.total_score)}"
            )
    finally:
        session.close()


# Entry point for direct script execution (streamlit run / AppTest).
if __name__ == "__main__":
    render()
