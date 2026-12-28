"""Ana Sayfa."""

import streamlit as st


def render() -> None:
    st.header("Ana Sayfa")
    st.caption(
        "Yerel akademik denetim çalışma alanı. Doküman analizi modülleri "
        "ilerleyen aşamalarda eklenecektir; bu kabuk yalnızca gezinmeyi doğrular."
    )
