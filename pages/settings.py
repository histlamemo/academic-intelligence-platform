"""Ayarlar / sistem durumu sayfası."""

import streamlit as st

from aip import config
from aip.ai_analysis.provider import DisabledProvider


def render() -> None:
    st.header("Ayarlar")
    st.write("**OpenAlex API anahtarı:**", "tanımlı" if config.openalex_api_key() else "tanımlı değil (anahtarsız kibar erişim)")
    st.write("**Crossref iletişim adresi (mailto):**", "tanımlı" if config.crossref_mailto() else "tanımlı değil")
    st.write("**Yapay zekâ sağlayıcısı:**", "devre dışı (Alfa — ücretli sağlayıcı yok)" if not DisabledProvider().is_configured() else "tanımlı")
    st.write("**Veritabanı:**", str(config.DATABASE_PATH))
    st.caption("Gizli bilgiler yalnızca ortam değişkenlerinden okunur ve asla görüntülenmez.")
