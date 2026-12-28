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


def render() -> None:
    st.header("Doküman Analizi")
    st.caption(
        "Metin tabanlı PDF'ler desteklenir. Taranmış PDF'lerde OCR yapılmaz; "
        "dokümanunuz hiçbir koşulda harici servislere gönderilmez."
    )

    uploaded = st.file_uploader("PDF yükleyin", type=["pdf"])
    if uploaded is None:
        st.info("Henüz doküman yüklenmedi.")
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
    if result.status == "scanned_or_image_only":
        st.warning(
            "Bu PDF taranmış görünüyor; Alfa sürümünde OCR desteklenmez. "
            "Lütfen metin tabanlı bir PDF yükleyin."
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
            st.text_area("Sayfa metni", page_row.extracted_text, height=300)
