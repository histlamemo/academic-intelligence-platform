"""Akademik Literatür Taraması sayfası (Aşama 3): OpenAlex + Crossref.

Akış deterministiktir: önce önbellek gösterilir, ardından senkron
yenileme yapılır ve taze sonuçlar görüntülenir. Arka plan işi yoktur.
Dokümanlar bu sayfadan hiçbir harici servise gönderilmez.
"""

import pandas as pd
import streamlit as st

from aip import db as aip_db
from aip.literature import cache, crossref, openalex
from aip.literature.client import LiteratureUnavailable


def _rows(records) -> list[dict]:
    rows = []
    for r in records:
        rows.append(
            {
                "Kaynak": "OpenAlex" if r.source == "openalex" else "Crossref",
                "Başlık": r.title or "—",
                "Yazarlar": ", ".join(r.authors) if r.authors else "—",
                "Yıl": r.year if r.year is not None else "—",
                "Dergi/Yayın": r.venue or "—",
                "DOI": r.doi_normalized or "—",
            }
        )
    return rows


def render() -> None:
    st.header("Akademik Literatür Taraması")
    st.caption(
        "Arama sonuçları yerelde önbelleğe alınır. "
        "Not: Anahtarsız OpenAlex erişiminde sonuçlar yalnızca ilk sayfayla sınırlıdır."
    )

    query = st.text_input("Arama terimi", placeholder="ör. akademik dürüstlük")
    source = st.radio("Kaynak", ["İkisi", "OpenAlex", "Crossref"], horizontal=True)

    if st.button("Ara") and query.strip():
        session = aip_db.get_session_factory()()
        try:
            aip_db.init_db()

            records = []
            errors: list[str] = []

            if source in ("İkisi", "OpenAlex"):
                try:
                    records += openalex.search(query.strip())
                except LiteratureUnavailable as exc:
                    errors.append(f"OpenAlex: {_reason_text(exc.reason)}")
            if source in ("İkisi", "Crossref"):
                try:
                    records += crossref.search(query.strip())
                except LiteratureUnavailable as exc:
                    errors.append(f"Crossref: {_reason_text(exc.reason)}")

            if records:
                rows = cache.upsert_many(session, records)
                st.caption(f"{len(rows)} kayıt önbelleğe alındı/güncellendi.")
                st.dataframe(pd.DataFrame(_rows(records)))
            elif errors:
                for err in errors:
                    st.warning(err)
                _show_cache_fallback(session, query)
            else:
                st.info("Sonuç bulunamadı.")
        finally:
            session.close()


def _reason_text(reason: str) -> str:
    return {
        "not_found": "kayıt bulunamadı",
        "rate_limited": "servis isteği sınırına ulaşıldı, bir süre sonra tekrar deneyin",
        "service_error": "servis geçici olarak yanıt vermiyor",
        "network_error": "ağ bağlantısı kurulamadı",
        "bad_request": "istek kabul edilmedi",
    }.get(reason, "servise ulaşılamadı")


def _show_cache_fallback(session, query: str) -> None:
    from sqlalchemy import select

    from aip import models

    rows = session.scalars(
        select(models.LiteratureResult).where(
            models.LiteratureResult.title.ilike(f"%{query.strip()}%")
        ).limit(25)
    ).all()
    if rows:
        st.caption("Önbellekten gösteriliyor (son bilinen kayıtlar):")
        for row in rows:
            st.write(f"- {row.title or '—'} ({row.source})")
