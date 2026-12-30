"""Doküman Analizi sayfası: PDF yükleme ve metin çıkarma (Aşama 3)."""

import streamlit as st
from sqlalchemy import select

from aip import db as aip_db
from aip import models
from aip.documents import extractor, ingest


def _status_label(status: str) -> str:
    return {
        "ready": "Hazır",
        "scanned_or_image_only": "Taranmış (desteklenmiyor)",
        "failed": "Okunamadı",
    }.get(status, status)


_TYPE_LABELS_TR = {
    "journal_article": "Dergi Makalesi",
    "thesis": "Tez",
    "conference_paper": "Konferans Bildirisi",
    "research_report": "Araştırma Raporu",
    "book_chapter": "Kitap Bölümü",
    "unknown": "Bilinmeyen Tür",
}

_KIND_LABELS_TR = {
    "abstract": "Özet",
    "introduction": "Giriş",
    "literature_review": "Literatür Taraması",
    "methodology": "Yöntem",
    "results": "Bulgular",
    "discussion": "Tartışma",
    "conclusion": "Sonuç",
    "references": "Kaynakça",
    "other": "Diğer",
}


def _render_library() -> None:
    """Document library (real rows only): name, date, pages, status."""
    from aip import db as _db

    session = _db.get_session_factory()()
    try:
        _db.init_db()
        docs = session.scalars(
            select(models.Document).order_by(models.Document.uploaded_at.desc())
        ).all()
        if not docs:
            st.info(
                "Henüz doküman yüklenmedi. Yukarıdan ilk PDF'inizi yükleyin; "
                "işlem tamamen bu bilgisayarda gerçekleşir."
            )
            return
        st.markdown("### Doküman Kitaplığı")
        st.caption(
            "Bir dokümanı seçtikten sonra 'Atıf ve Kaynakça Denetimi' sayfasından "
            "denetimi başlatın; sonuçlar ve önceki çalıştırmalar orada listelenir."
        )
        rows = []
        for d in docs:
            done = session.scalar(
                select(models.AnalysisRun.id)
                .where(
                    models.AnalysisRun.document_id == d.id,
                    models.AnalysisRun.status == "complete",
                )
                .order_by(models.AnalysisRun.id.desc())
            )
            rows.append(
                {
                    "Doküman": d.filename,
                    "Yükleme": d.uploaded_at.strftime("%d.%m.%Y %H:%M") if d.uploaded_at else "—",
                    "Sayfa": d.page_count or "—",
                    "Durum": _status_label(d.status),
                    "Denetim": "Tamamlandı (#%d)" % done if done else "Henüz yok",
                }
            )
        st.dataframe(rows, width="stretch", hide_index=True)
    finally:
        session.close()


def _render_section(section, depth: int = 0) -> None:
    indent = "&nbsp;" * (depth * 4)
    kind_label = _KIND_LABELS_TR.get(section.kind.value, section.kind.value)
    confidence_note = (
        "" if section.confidence >= 0.6 else " — **Belirsiz (düşük güven)**"
    )
    st.markdown(
        f"{indent}* **{kind_label}:** {section.title} "
        f"(sayfa {section.start_page}–{section.end_page}, güven "
        f"{section.confidence:.2f}){confidence_note}"
    )
    with st.expander(f"İçerik önizlemesi (sayfa {section.start_page}–{section.end_page})"):
        st.caption(section.content[:2000] if section.content else "(içerik çıkarılamadı)")
    for child in section.children:
        _render_section(child, depth + 1)


def render() -> None:
    st.markdown("# Dokümanlar")
    st.caption(
        "PDF yükleyin; yapı, atıflar, kaynakça ve risk tek denetim akışında değerlendirilsin."
    )

    with st.container(border=True):
        st.markdown("### Akademik Dokümanınızı Yükleyin")
        st.markdown(
            "PDF dosyanızı buraya bırakın veya bilgisayarınızdan seçin. "
            "Dosya boyutu en fazla **50 MB** olabilir. "
            "Dokümanınız yerel olarak işlenir; harici servislere gönderilmez."
        )
        st.caption(
            "Metin içermeyen, yalnızca taranmış sayfalardan oluşan PDF'lerde "
            "metin otomatik olarak okunamayabilir. Bu sürümde görüntüden metin "
            "tanıma (OCR) desteği bulunmamaktadır."
        )
        uploaded = st.file_uploader(
            "PDF seçin", type=["pdf"], label_visibility="collapsed"
        )
    if uploaded is None:
        _render_library()
        return

    data = uploaded.getvalue()
    session = aip_db.get_session_factory()()
    try:
        aip_db.init_db()
        try:
            result = ingest.ingest_upload(session, uploaded.name, data)
        except extractor.PdfExtractionError as exc:
            st.error(str(exc))
            return
    finally:
        session.close()

    doc = result.document
    st.success("Doküman işlendi.")
    st.write(f"**Dosya:** {doc.filename}")
    st.write(f"**Sayfa sayısı:** {result.page_count}")
    st.write(f"**Durum:** {_status_label(result.status)}")
    # NOTE (owner UAT): raw PDF metadata title/author and the flat
    # heading-candidate list were removed from this page — they added
    # noise (often the filename itself). Structure is shown below.

    # --- Document structure (Milestone 5 integration) -------------------
    st.markdown("## Doküman Yapısı")
    structure = result.structure
    if structure is None:
        st.info(
            "Bu doküman için yapı analizi yapılamadı "
            "(taranmış/başarısız yükleme veya metin katmanı yok)."
        )
    else:
        type_label = _TYPE_LABELS_TR.get(structure.document_type.value, structure.document_type.value)
        st.metric(
            "Doküman Türü",
            type_label,
            delta=f"güven {structure.type_confidence:.2f}",
        )
        st.caption(
            "Güven değerleri deterministik sezgisel göstergelerdir; "
            "istatistiksel olasılık değildir."
        )
        if structure.sections:
            for section in structure.sections:
                _render_section(section)
        else:
            st.info("Yapılandırılmış akademik bölüm tespit edilemedi.")
        if structure.missing_expected:
            missing_labels = ", ".join(
                _KIND_LABELS_TR.get(k.value, k.value)
                for k in structure.missing_expected
            )
            st.info(
                f"Beklenen ancak bulunamayan bölümler (yalnızca bilgi amaçlı; "
                f"hata değildir): {missing_labels}"
            )
    if result.status == "scanned_or_image_only":
        st.warning(
            "Bu PDF taranmış görünüyor ve metin katmanı bulunamadı. "
            "Yalnızca taranmış sayfalardan oluşan dokümanlarda metin otomatik "
            "olarak okunamaz; bu sürümde görüntüden metin tanıma (OCR) yoktur. "
            "Metni seçilebilir bir PDF yükleyin."
        )
    if result.skipped_pages:
        st.warning(
            "Metin sınırı aşan sayfalar atlandı: "
            + ", ".join(str(p) for p in result.skipped_pages)
            + " (sayfa başına 200.000 karakter sınırı)."
        )
    if result.dois:
        st.write("**Bulunan DOI'ler:**")
        for doi in result.dois:
            st.code(doi)
    else:
        st.caption("Dokümanda DOI bulunamadı.")

    page_numbers = list(range(1, result.page_count + 1))
    if page_numbers:
        chosen = st.selectbox("Sayfa önizlemesi", page_numbers)
        session = aip_db.get_session_factory()()
        try:
            page_row = session.scalar(
                select(models.DocumentPage).where(
                    models.DocumentPage.document_id == doc.id,
                    models.DocumentPage.page_number == chosen,
                )
            )
        finally:
            session.close()
        if page_row is not None:
            # Stored text may predate glyph repair: repair on display.
            from aip.documents.extractor import repair_extracted_text

            st.text_area(
                "Sayfa metni",
                repair_extracted_text(page_row.extracted_text or ""),
                height=300,
            )


# Entry point for direct script execution (streamlit run / multipage file-based page).
if __name__ == "__main__":
    render()
