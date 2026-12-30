"""Akademik Standart Denetimi sayfası (Aşama 4, Adım 6).

APA bulguları denetim servisinin ürettiği Finding kayıtlarından okunur;
bu sayfa denetim mantığını yeniden uygulamaz.
"""

import streamlit as st
from sqlalchemy import select

from aip import models
from pages._common import latest_run, pick_document, session_scope

SEVERITY_LABELS_TR = {
    "info": "Bilgi",
    "low": "Düşük önem",
    "medium": "Orta önem",
    "high": "Yüksek önem",
}

CATEGORY_LABELS_TR = {
    "apa_reference_format": "Kaynakça Biçimi",
    "apa_document_level": "Doküman Düzeyi",
}


def render() -> None:
    st.markdown("# Akademik Standartlar")
    st.caption(
        "Bulgular deterministik APA 7 kurallarından üretilir. Düşük güvenle "
        "çıkarılan alanlardan ihlal üretilmez; italik bilgisi PDF metninden "
        "doğrulanamadığı için italik eksikliği iddia edilmez."
    )

    session = session_scope()
    try:
        document = pick_document(session, key="apa_document")
        if document is None:
            return

        # NOTE (owner UAT): run picker removed — with a single completed
        # run it changed nothing. Latest completed run is used directly.
        run = latest_run(session, document.id)
        if run is None:
            st.info("Bu doküman için tamamlanmış denetim yok. Önce 'Atıf ve Kaynakça Denetimi' sayfasından denetimi başlatın.")
            return

        findings = session.scalars(
            select(models.Finding)
            .where(
                models.Finding.analysis_run_id == run.id,
                models.Finding.category.in_(
                    ["apa_reference_format", "apa_document_level"]
                ),
            )
            .order_by(models.Finding.id)
        ).all()

        refs = {
            r.id: r
            for r in session.scalars(
                select(models.Reference).where(
                    models.Reference.document_id == document.id
                )
            ).all()
        }

        # Coverage: low-confidence references whose checks were skipped.
        low_conf_refs = [
            r for r in refs.values()
            if r.parse_confidence is not None and r.parse_confidence < 0.6
        ]
        if low_conf_refs:
            st.warning(
                f"{len(low_conf_refs)} kaynakça girişinin çıkarım güveni düşük; "
                "bu girişlerde APA kontrolleri uygulanmadı ve ihlal üretilmedi."
            )

        if not findings:
            st.success("APA bulgusu yok.")
            return

        st.write(f"**{len(findings)} APA bulgusu** (denetim #{run.id})")
        from pages._theme import severity_badge

        from aip.documents.extractor import repair_reference_text

        # Grouped, collapsed by default (owner UAT: page was endless).
        # Summary line per category; details expand on demand.
        for category in ("apa_reference_format", "apa_document_level"):
            group = [f for f in findings if f.category == category]
            if not group:
                continue
            label = CATEGORY_LABELS_TR.get(category, category)
            with st.expander(f"{label} — {len(group)} bulgu"):
                for f in group:
                    sev = SEVERITY_LABELS_TR.get(f.severity, f.severity)
                    st.markdown(
                        f"**{severity_badge(f.severity, sev)}** "
                        f"{repair_reference_text(f.explanation) or f.explanation}",
                        unsafe_allow_html=True,
                    )
                    st.write(f"- **Sayfa:** {f.page_number or '—'}")
                    st.write(
                        f"- **Kanıt:** {repair_reference_text(f.evidence_text) or f.evidence_text}"
                    )
                    if f.suggestion:
                        st.write(
                            f"- **Öneri:** {repair_reference_text(f.suggestion) or f.suggestion}"
                        )
                    if f.reference_id and f.reference_id in refs:
                        target = refs[f.reference_id]
                        st.caption(
                            "İlgili kaynakça girdisi: "
                            f"{(repair_reference_text(target.raw_text) or '')[:160]}"
                        )
                    st.divider()
    finally:
        session.close()


# Entry point for direct script execution (streamlit run / AppTest).
# In the multipage app, app.py invokes render() via st.Page instead;
# the __main__ guard prevents double execution in that mode.
if __name__ == "__main__":
    render()
