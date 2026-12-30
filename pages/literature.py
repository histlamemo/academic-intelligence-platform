"""Literatür Keşfi sayfası (Aşama 3): yalnızca OpenAlex.

Akış deterministiktir: önce önbellek gösterilir, ardından senkron
yenileme yapılır ve taze sonuçlar görüntülenir. Arka plan işi yoktur.
Crossref bu sayfada görünmez; DOI doğrulamada backend'de kullanılmaya
devam eder. Dokümanlar bu sayfadan hiçbir harici servise gönderilmez.
"""

import streamlit as st

from aip import db as aip_db
from aip.literature import cache, openalex
from aip.literature.client import LiteratureUnavailable

_YEAR_OPTIONS = ["Tümü", "2024 ve sonrası", "2020–2023", "2019 ve öncesi"]


def _year_filter(records, choice: str):
    if choice == "Tümü":
        return records
    if choice == "2024 ve sonrası":
        return [r for r in records if (r.year or 0) >= 2024]
    if choice == "2020–2023":
        return [r for r in records if r.year and 2020 <= r.year <= 2023]
    return [r for r in records if r.year and r.year <= 2019]


def _render_results(records) -> None:
    for r in records:
        doi_html = (
            f'<a href="https://doi.org/{r.doi_normalized}" target="_blank">{r.doi_normalized}</a>'
            if r.doi_normalized
            else "—"
        )
        authors = ", ".join(r.authors) if r.authors else "—"
        st.markdown(
            f"**{r.title or 'Başlıksız kayıt'}**  \n"
            f"{authors} · {r.year or '—'} · {r.venue or '—'} · DOI: {doi_html}",
            unsafe_allow_html=True,
        )
        st.divider()


def render() -> None:
    st.markdown("# Literatür Keşfi")
    st.caption(
        "Arama sonuçları OpenAlex üzerinden alınır ve yerelde önbelleğe alınır. "
        "Sonuçlar ilk sayfayla sınırlıdır; dokümanlarınız harici servislere gönderilmez."
    )

    query = st.text_input("Arama terimi", placeholder="ör. akademik dürüstlük, yazar adı, anahtar kelime")
    year_choice = st.selectbox("Yayın yılı", _YEAR_OPTIONS, index=0)
    sort_choice = st.radio(
        "Sırala", ["İlgililik", "Yıl (yeni önce)", "Yıl (eski önce)"], horizontal=True
    )

    if st.button("Ara") and query.strip():
        with st.spinner("OpenAlex'te aranıyor…"):
            session = aip_db.get_session_factory()()
            try:
                aip_db.init_db()
                try:
                    records = openalex.search(query.strip())
                except LiteratureUnavailable as exc:
                    st.warning(
                        "Literatür servisine şu anda ulaşılamadı "
                        f"({_reason_text(exc.reason)}). Sonuç uydurulmadı; "
                        "bağlantınızı kontrol edip tekrar deneyin."
                    )
                    _show_cache_fallback(session, query)
                    return

                if records:
                    rows = cache.upsert_many(session, records)
                    st.caption(f"{len(rows)} kayıt önbelleğe alındı/güncellendi.")
                    shown = _year_filter(records, year_choice)
                    if sort_choice == "Yıl (yeni önce)":
                        shown = sorted(shown, key=lambda r: r.year or 0, reverse=True)
                    elif sort_choice == "Yıl (eski önce)":
                        shown = sorted(shown, key=lambda r: r.year or 0)
                    if shown:
                        _render_results(shown)
                    else:
                        st.info("Bu yıl aralığında sonuç bulunamadı.")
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
    from aip.literature.schemas import LiteratureRecord

    rows = session.scalars(
        select(models.LiteratureResult).where(
            models.LiteratureResult.title.ilike(f"%{query.strip()}%")
        ).limit(25)
    ).all()
    if rows:
        st.caption("Önbellekten gösteriliyor (son bilinen kayıtlar):")
        records = [
            LiteratureRecord(
                source=row.source,
                external_id=row.external_id,
                doi_normalized=row.doi_normalized,
                title=row.title,
                authors=row.authors or [],
                year=row.year,
                venue=row.venue,
                raw=row.raw_json or {},
            )
            for row in rows
        ]
        _render_results(records)


# Entry point for direct script execution (streamlit run / multipage file-based page).
if __name__ == "__main__":
    render()
