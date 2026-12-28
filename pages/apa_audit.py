"""Akademik Standart Denetimi sayfası (Aşama 4, Adım 6).

APA bulguları denetim servisinin ürettiği Finding kayıtlarından okunur;
bu sayfa denetim mantığını yeniden uygulamaz.
"""

import streamlit as st
from sqlalchemy import select

from aip import models
from pages._common import pick_document, pick_run, session_scope

SEVERITY_LABELS_TR = {
    "info": "Bilgi",
    "low": "Düşük",
    "medium": "Orta",
    "high": "Yüksek",
}

CATEGORY_LABELS_TR = {
    "apa_reference_format": "Kaynakça Biçimi",
    "apa_document_level": "Doküman Düzeyi",
}


def render() -> None:
    st.markdown("# Akademik Standart Denetimi")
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

        run = pick_run(session, document.id, key="apa_run")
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
        for category in ("apa_reference_format", "apa_document_level"):
            group = [f for f in findings if f.category == category]
            if not group:
                continue
            label = CATEGORY_LABELS_TR.get(category, category)
            st.subheader(f"{label} ({len(group)})")
            for f in group:
                sev = SEVERITY_LABELS_TR.get(f.severity, f.severity)
                st.write(f"#### [{sev}] {f.explanation}")
                st.write(f"- **Sayfa:** {f.page_number or '—'}")
                st.write(f"- **Kanıt:** {f.evidence_text}")
                if f.suggestion:
                    st.write(f"- **Öneri:** {f.suggestion}")
                if f.reference_id and f.reference_id in refs:
                    target = refs[f.reference_id]
                    st.caption(
                        "İlgili kaynakça girdisi: "
                        f"{target.raw_text[:160]}"
                    )
                st.divider()
    finally:
        session.close()


# Entry point for direct script execution (streamlit run / AppTest).
# In the multipage app, app.py invokes render() via st.Page instead;
# the __main__ guard prevents double execution in that mode.
if __name__ == "__main__":
    render()
