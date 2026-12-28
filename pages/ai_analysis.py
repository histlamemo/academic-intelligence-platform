"""Yapay Zekâ Analizi sayfası — Alfa sürümünde tasarım gereği devre dışı."""

import streamlit as st

from aip.ai_analysis.provider import DisabledProvider


def render() -> None:
    st.header("Yapay Zekâ Analizi")
    provider = DisabledProvider()
    if not provider.is_configured():
        st.warning(
            "Yapay zekâ analizi yapılandırılmadı. Alfa sürümünde ücretli bir yapay zekâ "
            "sağlayıcısı bağlı değildir ve uygulama bir yapay zekâ API anahtarı gerektirmez. "
            "Alfa sürümündeki tüm denetim özellikleri deterministiktir. "
            "Not: Claude Pro/Max aboneliği API erişimi sağlamaz; bulut API'leri ayrıca ücretlendirilir."
        )
