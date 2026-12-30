"""Ayarlar / sistem durumu sayfası."""

import streamlit as st

from aip import config
from aip.ai_analysis.provider import DisabledProvider


def render() -> None:
    st.markdown("# Bilgiler")
    with st.container(border=True):
        st.markdown("### Sistem Durumu")
        issues = config.validate_config()
        if issues:
            for issue in issues:
                st.warning(issue)
        else:
            st.success("Yapılandırma geçerli.")
        st.write("**OpenAlex API anahtarı:**", "tanımlı" if config.openalex_api_key() else "tanımlı değil (anahtarsız erişim)")
        st.write("**Crossref iletişim adresi (mailto):**", "tanımlı" if config.crossref_mailto() else "tanımlı değil")
        st.write("**Yapay zekâ sağlayıcısı:**", "devre dışı (Alfa — ücretli sağlayıcı yok)" if not DisabledProvider().is_configured() else "tanımlı")
        active_url = config.database_url()
        is_demo = "demo" in active_url.lower()
        st.write(
            "**Veritabanı:**",
            f"{active_url} ({'Demo' if is_demo else 'Üretim'})",
        )
        st.caption("Gizli bilgiler yalnızca ortam değişkenlerinden okunur ve asla görüntülenmez.")


# Entry point for direct script execution (streamlit run / multipage file-based page).
if __name__ == "__main__":
    render()
