"""Akademik Zekâ Platformu — Streamlit giriş noktası.

Stage 2: navigation shell only. Page bodies are real (render functions)
but feature implementations arrive in later stages, per the approved
roadmap. Nothing here pretends a feature works before it is built.

PAGE_DEFINITIONS is plain data (title, icon, url_path, render callable)
defined independently of st.Page objects, so tests can validate URL-path
uniqueness and labels without a running Streamlit script context —
st.Page.url_path raises outside one. main() simply materializes them.
"""

import streamlit as st

from pages import (
    ai_analysis,
    apa_audit,
    citations,
    documents,
    history,
    home,
    literature,
    risk_map,
    settings,
)

# url_path "" marks the default page at the root (Ana Sayfa).
PAGE_DEFINITIONS: list[dict] = [
    {"render": home.render, "title": "Ana Sayfa", "icon": "🏠", "url_path": ""},
    {"render": literature.render, "title": "Akademik Literatür Taraması", "icon": "🔎", "url_path": "literature"},
    {"render": documents.render, "title": "Doküman Analizi", "icon": "📄", "url_path": "documents"},
    {"render": apa_audit.render, "title": "Akademik Standart Denetimi", "icon": "📏", "url_path": "apa-audit"},
    {"render": citations.render, "title": "Atıf ve Kaynakça Denetimi", "icon": "✅", "url_path": "audit"},
    {"render": ai_analysis.render, "title": "Yapay Zekâ Analizi", "icon": "🤖", "url_path": "ai-analysis"},
    {"render": risk_map.render, "title": "Güvenilirlik ve Risk Haritası", "icon": "🗺️", "url_path": "risk-map"},
    {"render": history.render, "title": "Analiz Geçmişi", "icon": "🕘", "url_path": "history"},
    {"render": settings.render, "title": "Ayarlar", "icon": "⚙️", "url_path": "settings"},
]


def build_pages() -> list[st.Page]:
    """Materialize PAGE_DEFINITIONS as st.Page objects (empty path = default)."""
    pages = []
    for spec in PAGE_DEFINITIONS:
        kwargs = {"title": spec["title"], "icon": spec["icon"]}
        if spec["url_path"]:
            kwargs["url_path"] = spec["url_path"]
        pages.append(st.Page(spec["render"], **kwargs))
    return pages


def main() -> None:
    st.set_page_config(page_title="Akademik Zekâ Platformu", layout="wide")
    st.title("Akademik Zekâ Platformu")

    page = st.navigation(build_pages())
    page.run()


if __name__ == "__main__":
    main()
