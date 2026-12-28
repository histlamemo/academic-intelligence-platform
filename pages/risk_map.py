"""Güvenilirlik ve Risk Haritası sayfası — ilerleyen aşamada (risk motoru temeli hazır)."""

import streamlit as st


def render() -> None:
    st.header("Güvenilirlik ve Risk Haritası")
    st.info(
        "Henüz uygulanmadı (Aşama 5). Skorlama motorunun temeli "
        "aip/risk/scoring.py içinde hazırdır; bu sayfa puanları kapsama oranı, "
        "bulgu sayıları ve kanıtlarıyla birlikte sunacaktır."
    )
    st.caption(
        "Sayısal puan yalnızca tespit edilen atıf, kaynakça ve biçimlendirme "
        "sorunlarını gösterir; genel akademik kaliteyi veya bilimsel geçerliliği ölçmez."
    )
