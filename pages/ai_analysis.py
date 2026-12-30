"""Yapay Zekâ sayfası — durum bilgisi (özellik yok, dürüst sunum)."""

import streamlit as st

from aip.ai_analysis.provider import DisabledProvider


def render() -> None:
    st.markdown("# Yapay Zekâ")
    provider = DisabledProvider()
    with st.container(border=True):
        st.markdown("### Yapay Zekâ Destekli Analiz")
        if not provider.is_configured():
            st.info(
                "Yapay zekâ destekli analiz şu anda etkin değil. "
                "Platformun mevcut akademik denetimleri, belirlenmiş kurallar "
                "ve doğrulanabilir bibliyografik veriler üzerinden çalışmaya devam ediyor."
            )
        st.markdown("**Şu anda kullanılabilenler (deterministik):**")
        st.markdown(
            "- Kaynakça çıkarma ve metin içi atıf eşleştirme\n"
            "- DOI ve bibliyografik kayıt doğrulaması\n"
            "- Akademik standart denetimi (uygulanan alt küme)\n"
            "- Açıklanabilir güvenilirlik ve risk değerlendirmesi\n"
            "- Doküman yapısı ve bölüm analizi"
        )
        st.markdown("**Planlananlar (henüz yok):**")
        st.markdown(
            "- Yazım kalitesi ve ifade tekrarı incelemesi\n"
            "- Dilsel belirsizlik ve kanıt zayıflığı işaretleri\n\n"
            "Bu özellikler etkinleştirilmeden önce açık kullanıcı onayı alınır; "
            "doküman içeriği onayınız olmadan harici servislere gönderilmez."
        )


# Entry point for direct script execution (streamlit run / multipage file-based page).
if __name__ == "__main__":
    render()
