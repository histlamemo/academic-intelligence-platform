"""Güvenilirlik ve Risk Haritası sayfası (Aşama 4, Adım 6).

Puan, mevcut risk motorunun ürettiği RiskAssessment/RiskFactor
kayıtlarından okunur; bu sayfa puanı yeniden hesaplamaz.
"""

import plotly.express as px
import streamlit as st
from sqlalchemy import select

from aip import models
from pages._common import latest_run, pick_document, session_scope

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
    st.markdown("# Güvenilirlik ve Risk")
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

        # NOTE (owner UAT): run picker removed — it changed nothing with a
        # single completed run. Latest completed run is used directly.
        run = latest_run(session, document.id)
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

        from pages._theme import band_explanation, fmt_score_of_100

        band_label = BAND_LABELS_TR.get(assessment.band or "", "—")
        st.metric("Risk Puanı (100 üzerinden)", fmt_score_of_100(assessment.total_score))
        st.write(f"**Grup:** {band_label} — {band_explanation(assessment.band)}")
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
            # NOTE (owner UAT): the contribution bar chart was removed
            # by request; factors below carry the same information.
            st.subheader("Risk Faktörleri")
            for f in factors:
                label = CATEGORY_LABELS_TR.get(f.category, f.category)
                with st.expander(
                    f"{label} — bulgu {f.finding_count}, "
                    f"risk puanı {_fmt(f.contribution)}"
                ):
                    st.write(
                        f"Etkilenen birim {f.affected_count} · "
                        f"kontrol edilen {f.checked_count}/{f.eligible_count} · "
                        f"kapsama {_fmt(f.coverage)}"
                    )
                    if f.finding_count == 0 and f.included_in_score:
                        st.caption(
                            "Bu kategoride sorun bulunmadı; kontrol edilen "
                            "birimlerin tamamında sorun tespit edilmedi."
                        )
                    elif f.explanation:
                        st.caption(
                            f.explanation.replace(
                                "checked units affected",
                                "kontrol edilen birim etkilendi",
                            ).replace(
                                "mean per-unit severity",
                                "birim başına ortalama önem",
                            )
                        )
                    if not f.included_in_score:
                        st.caption(
                            "Puan dışında: "
                            + (f.exclusion_reason or "uygulanamadı")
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
        from aip.documents.extractor import repair_reference_text

        _SEV_TR = {"low": "Düşük", "medium": "Orta", "high": "Yüksek", "info": "Bilgi"}
        # Group by category: one summary line per category, details in a
        # collapsed expander (owner UAT: page was endless with per-item DOI
        # Yok / Orphan bulguları tek tek).
        groups: dict[str, list] = {}
        for f in findings:
            groups.setdefault(f.category, []).append(f)
        order = [c for c in CATEGORY_LABELS_TR if c in groups]
        for category in order:
            items = groups[category]
            label = CATEGORY_LABELS_TR.get(category, category)
            with st.expander(f"{label} — {len(items)} bulgu"):
                for f in items:
                    st.write(
                        f"- [{_SEV_TR.get(f.severity, f.severity)}] "
                        f"{repair_reference_text(f.explanation) or f.explanation} "
                        f"(sayfa {f.page_number or '—'})"
                    )
                    if f.evidence_text:
                        st.caption(
                            f"Kanıt: {(repair_reference_text(f.evidence_text) or '')[:200]}"
                        )

        # NOTE (owner UAT): the "Önceki Denetimler" table at the bottom of
        # this page was removed by owner request. Past runs remain
        # selectable via the run picker above; history data is untouched.
    finally:
        session.close()


# Entry point for direct script execution (streamlit run / AppTest).
# In the multipage app, app.py invokes render() via st.Page instead;
# the __main__ guard prevents double execution in that mode.
if __name__ == "__main__":
    render()
