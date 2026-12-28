"""Güvenilirlik ve Risk Haritası sayfası (Aşama 4, Adım 6).

Puan, mevcut risk motorunun ürettiği RiskAssessment/RiskFactor
kayıtlarından okunur; bu sayfa puanı yeniden hesaplamaz.
"""

import plotly.express as px
import streamlit as st
from sqlalchemy import select

from aip import models
from pages._common import pick_document, pick_run, session_scope

BAND_LABELS_TR = {
    "low": "Düşük",
    "moderate": "Orta",
    "high": "Yüksek",
}

CATEGORY_LABELS_TR = {
    "doi_metadata_conflict": "DOI Metaveri Çakışması",
    "duplicate_reference": "Tekrarlayan Kaynakça",
    "unmatched_citation": "Eşleşmeyen Atıf",
    "orphan_reference": "Atıflanmamış Kaynak",
    "doi_missing": "DOI Yok",
    "doi_not_found_or_unverified": "DOI Doğrulanamadı",
    "apa_reference_format": "APA Kaynakça Biçimi",
    "apa_document_level": "APA Doküman Düzeyi",
}

EVIDENCE_LABELS_TR = {
    "sufficient": "Yeterli kanıt",
    "low_confidence": "Düşük güven — dikkatli yorumlayın",
    "insufficient_evidence": "Yetersiz kanıt — puan karşılaştırılabilir değil",
}


def _fmt(value, digits: int = 2) -> str:
    if value is None:
        return "—"
    return f"{float(value):.{digits}f}"


def render() -> None:
    st.markdown("# Güvenilirlik ve Risk Haritası")
    st.caption(
        "Sayısal puan yalnızca tespit edilen atıf, kaynakça ve biçimlendirme "
        "sorunlarını gösterir; genel akademik kaliteyi veya bilimsel "
        "geçerliliği ölçmez. Her puan, kaydedilmiş bulgular ve skorlama "
        "parametreleriyle yeniden üretilebilir."
    )

    session = session_scope()
    try:
        document = pick_document(session, key="risk_document")
        if document is None:
            return

        run = pick_run(session, document.id, key="risk_run")
        if run is None:
            st.info("Bu doküman için risk değerlendirmesi yok. Önce denetimi başlatın.")
            return
        assessment = session.scalar(
            select(models.RiskAssessment)
            .where(models.RiskAssessment.analysis_run_id == run.id)
            .order_by(models.RiskAssessment.id.desc())
        )
        if assessment is None:
            st.warning(
                "Bu denetim için risk değerlendirmesi kaydedilmemiş "
                "(örn. yetersiz kanıt nedeniyle puan üretilmemiş olabilir)."
            )
            return

        band_label = BAND_LABELS_TR.get(assessment.band or "", "—")
        st.metric("Risk Puanı", _fmt(assessment.total_score, 1))
        st.write(f"**Grup:** {band_label}")
        st.write(
            f"**Kanıt durumu:** "
            f"{EVIDENCE_LABELS_TR.get(assessment.evidence_status, assessment.evidence_status)}"
        )
        st.write(
            f"**Kapsama:** {_fmt(assessment.evidence_coverage)} · "
            f"**Kaynakça sayısı:** {assessment.reference_count}"
        )
        if assessment.evidence_status == "insufficient_evidence":
            st.warning(
                "Yetersiz kanıt nedeniyle puan gruplandırma olmadan gösteriliyor; "
                "diğer dokümanlarla karşılaştırmayın."
            )
        elif assessment.band is None:
            st.info("Puan hesaplandı ancak gruplandırma için kanıt yetersiz.")

        factors = assessment.factors
        if factors:
            chart_data = [
                {
                    "Kategori": CATEGORY_LABELS_TR.get(f.category, f.category),
                    "Katkı": float(f.contribution or 0),
                }
                for f in factors
                if f.included_in_score
            ]
            if chart_data:
                fig = px.bar(
                    chart_data,
                    x="Kategori",
                    y="Katkı",
                    title="Kategori Bazında Puan Katkısı",
                )
                st.plotly_chart(fig, width="stretch")

            st.subheader("Risk Faktörleri")
            for f in factors:
                label = CATEGORY_LABELS_TR.get(f.category, f.category)
                st.write(
                    f"- **{label}**: katkı {_fmt(f.contribution)}, "
                    f"bulgu {f.finding_count}, etkilenen birim {f.affected_count}, "
                    f"kontrol edilen {f.checked_count}/{f.eligible_count}, "
                    f"kapsama {_fmt(f.coverage)}"
                )
                if f.explanation:
                    st.caption(f.explanation)
                if not f.included_in_score:
                    st.caption(
                        "Puan dışında: " + (f.exclusion_reason or "uygulanamadı")
                    )
                if f.coverage is not None and f.coverage < 0.6:
                    st.caption(
                        "Düşük kapsama: bu kategoride eksik kanıt var; "
                        "bulgu yokluğu sorun yokluğu anlamına gelmez."
                    )

        st.subheader("Dayanak Bulgular")
        findings = session.scalars(
            select(models.Finding)
            .where(models.Finding.analysis_run_id == assessment.analysis_run_id)
            .order_by(models.Finding.id)
        ).all()
        if not findings:
            st.info("Bu denetimde bulgu yok.")
        for f in findings:
            st.write(
                f"- [{f.severity}] {CATEGORY_LABELS_TR.get(f.category, f.category)}: "
                f"{f.explanation} (sayfa {f.page_number or '—'})"
            )
            if f.evidence_text:
                st.caption(f"Kanıt: {f.evidence_text[:200]}")

        st.subheader("Önceki Denetimler")
        history = session.scalars(
            select(models.RiskAssessment)
            .where(models.RiskAssessment.document_id == document.id)
            .order_by(models.RiskAssessment.id.desc())
        ).all()
        if len(history) > 1:
            st.dataframe(
                [
                    {
                        "Denetim #": a.analysis_run_id,
                        "Puan": a.total_score,
                        "Grup": BAND_LABELS_TR.get(a.band or "", "—"),
                        "Kapsama": a.evidence_coverage,
                    }
                    for a in reversed(history)
                ]
            )
        elif history:
            st.caption("Karşılaştırma için tek denetim kaydı var.")
    finally:
        session.close()


# Entry point for direct script execution (streamlit run / AppTest).
# In the multipage app, app.py invokes render() via st.Page instead;
# the __main__ guard prevents double execution in that mode.
if __name__ == "__main__":
    render()
