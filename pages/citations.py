"""Atıf ve Kaynakça Denetimi sayfası (Aşama 4, Adım 6).

Denetim mantığı bu sayfada yeniden yazılmaz: çalıştırma mevcut
`aip.audit.service.run_audit` üzerinden yapılır; manuel kararlar
mevcut koruma kurallarına sahip yardımcılarla uygulanır.
"""

from datetime import datetime, timezone

import streamlit as st
from sqlalchemy import select

from aip import models
from aip.audit import citations as citations_mod
from aip.audit import service as audit_service
from pages._common import (
    MATCH_LABELS_TR,
    REVIEW_LABELS_TR,
    STATUS_LABELS_TR,
    pick_document,
    session_scope,
)


def _doi_label(ref: models.Reference) -> str:
    status = ref.doi_verification_status
    base = STATUS_LABELS_TR.get(status, status)
    if status == "verified_match" and ref.doi_verification_outcome:
        # Partial verifications carry an outcome note.
        if "ayrış" in ref.doi_verification_outcome or "çeliş" in ref.doi_verification_outcome:
            return "Kısmen doğrulanmış"
    return base


def render() -> None:
    st.markdown("# Atıf ve Kaynakça")
    st.caption(
        "Denetim deterministiktir; DOI bilgileri yalnızca bibliyografik "
        "kayıtlar üzerinden doğrulanır. DOI bulunamaması kaynağın geçersiz "
        "olduğu anlamına gelmez."
    )

    session = session_scope()
    try:
        document = pick_document(session)
        if document is None:
            return

        if st.button("Denetimi Başlat"):
            with st.spinner("Denetim çalıştırılıyor…"):
                try:
                    result = audit_service.run_audit(session, document.id)
                except Exception:
                    session.rollback()
                    st.error(
                        "Denetim tamamlanamadı. Hata denetim kaydı olarak "
                        "saklandı; lütfen dokümanı kontrol edip tekrar deneyin."
                    )
                    return
            from pages._theme import fmt_score_of_100, humanize_skipped

            st.success(
                f"Denetim tamamlandı: {result.finding_count} bulgu, "
                f"puan {fmt_score_of_100(result.total_score)}"
            )
            for warning in humanize_skipped(result.warnings):
                st.warning(warning)

        st.subheader("Kaynakça Girişleri")
        refs = session.scalars(
            select(models.Reference)
            .where(models.Reference.document_id == document.id)
            .order_by(models.Reference.id)
        ).all()
        if not refs:
            st.info("Bu doküman için kaynakça girişi çıkarılmadı. 'Denetimi Başlat' ile çıkarın.")
        from aip.documents.extractor import repair_reference_text

        for ref in refs:
            # Stored fields may predate extraction repair: repair on read
            # for display and form defaults (manual edits still save as-is).
            disp_authors = repair_reference_text(ref.authors)
            disp_title = repair_reference_text(ref.title)
            low_conf = ref.parse_confidence is not None and ref.parse_confidence < 0.6
            heading = (
                f"{disp_authors or 'Yazarı çıkarılamadı'} "
                f"({ref.year or 'yılı belirsiz'}) — "
                f"{disp_title or 'Başlık çıkarılamadı — metni kontrol edin'}"
            )
            from pages._theme import status_badge

            with st.expander(heading):
                # Compact meta line (owner UAT): page + confidence only.
                # The editable form below IS the field display — no repeats.
                conf = ref.parse_confidence
                meta_parts = [f"Sayfa {ref.page_number or '—'}"]
                if conf is not None:
                    meta_parts.append(
                        f"Çıkarım güveni {conf:.2f}"
                        + (" (düşük — inceleyin)" if low_conf else "")
                    )
                st.markdown(
                    status_badge(ref.doi_verification_status, _doi_label(ref))
                    + f' <span class="aip-muted">{" · ".join(meta_parts)} · '
                    f"{REVIEW_LABELS_TR.get(ref.review_status, ref.review_status)}</span>",
                    unsafe_allow_html=True,
                )
                if ref.doi_verification_outcome:
                    st.caption(ref.doi_verification_outcome)
                with st.expander("Orijinal çıkarılan metin"):
                    st.caption(repair_reference_text(ref.original_extracted_text) or "")

                if ref.review_status != models.ReviewStatus.EXCLUDED.value:
                    authors = st.text_input("Yazarlar", disp_authors or "", key=f"auth_{ref.id}")
                    year = st.number_input(
                        "Yıl", value=int(ref.year or 0), step=1, key=f"year_{ref.id}"
                    )
                    title = st.text_input("Başlık", disp_title or "", key=f"title_{ref.id}")
                    doi = st.text_input("DOI", ref.doi_normalized or "", key=f"doi_{ref.id}")
                    col1, col2, col3 = st.columns(3)
                    if col1.button("Düzeltmeyi Kaydet", key=f"save_{ref.id}"):
                        ref.authors = authors or None
                        ref.year = int(year) or None
                        ref.title = title or None
                        ref.doi_normalized = doi.strip().lower() or None
                        ref.raw_text = (
                            f"{authors} ({int(year) or ''}). {title}."
                        ).strip()
                        ref.review_status = models.ReviewStatus.MANUALLY_CORRECTED.value
                        ref.reviewed_at = datetime.now(timezone.utc)
                        session.commit()
                        st.success("Düzeltme kaydedildi. Yeni denetim çalıştırdığınızda korunacaktır.")
                        st.rerun()
                    if col2.button("Onayla", key=f"confirm_{ref.id}"):
                        ref.review_status = models.ReviewStatus.MANUALLY_CONFIRMED.value
                        ref.reviewed_at = datetime.now(timezone.utc)
                        session.commit()
                        st.rerun()
                    if col3.button("Kapsam Dışına Al", key=f"exclude_{ref.id}"):
                        ref.review_status = models.ReviewStatus.EXCLUDED.value
                        ref.reviewed_at = datetime.now(timezone.utc)
                        session.commit()
                        st.rerun()

        st.subheader("Metin İçi Atıflar")
        cites = session.scalars(
            select(models.Citation)
            .where(models.Citation.document_id == document.id)
            .order_by(models.Citation.id)
        ).all()
        if not cites:
            st.info("Atıf bulunamadı.")
        for cite in cites:
            from pages._theme import MATCH_COLORS, badge

            # Stored cited_text may predate glyph repair: repair on display.
            display_text = repair_reference_text(cite.cited_text) or cite.cited_text
            st.markdown(
                f"- `{display_text}` — sayfa {cite.page_number or '—'} — "
                + badge(
                    MATCH_LABELS_TR.get(cite.match_status, cite.match_status),
                    MATCH_COLORS.get(cite.match_status, "#64748B"),
                ),
                unsafe_allow_html=True,
            )
            if cite.match_status == "uncertain" and cite.candidates:
                options = {
                    cand.reference_id: (
                        f"{(repair_reference_text(cand.reference.raw_text) or '')[:80]} (aday puanı: {cand.score})"
                        if cand.reference
                        else str(cand.reference_id)
                    )
                    for cand in cite.candidates
                }
                picked = st.selectbox(
                    "Eşleştirilecek kaynakça girisini seçin",
                    list(options.keys()),
                    format_func=lambda rid: options[rid],
                    key=f"pick_{cite.id}",
                )
                if st.button("Seçimi Doğrula", key=f"verify_{cite.id}"):
                    citations_mod.manual_verify(session, cite.id, picked)
                    session.commit()
                    st.success("Atıf manuel olarak doğrulandı (aday geçmişi korundu).")
                    st.rerun()
                if st.button("Reddet", key=f"reject_{cite.id}"):
                    citations_mod.manual_reject(session, cite.id)
                    session.commit()
                    st.rerun()
    finally:
        session.close()


# Entry point for direct script execution (streamlit run / AppTest).
# In the multipage app, app.py invokes render() via st.Page instead;
# the __main__ guard prevents double execution in that mode.
if __name__ == "__main__":
    render()
