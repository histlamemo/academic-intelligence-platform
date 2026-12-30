"""Akademik Zekâ Platformu — Streamlit entry point (Phase 3 navigation).

Pages are registered FILE-BASED (paths under pages/), titles/icons via
st.Page kwargs. Routing (st.navigation) and sidebar links
(st.page_link) use the same files, so Streamlit's page validation
always matches. (Callable-based st.Page objects mixed with file-based
registration raise StreamlitAPIException at runtime — found in
stabilization; do not regress to callables here.)

PAGE_DEFINITIONS stays plain, testable data (title, icon, url_path,
group, file). Analysis History is intentionally NOT registered; its
data/services remain intact (see ROADMAP.md).
"""

from pathlib import Path

import streamlit as st

PAGES_DIR = Path(__file__).resolve().parent / "pages"

# url_path "" marks the default page (Dashboard) at the root.
# Icons: Material symbols (monochrome, single family — owner UAT).
PAGE_DEFINITIONS: list[dict] = [
    # WORKSPACE
    {"file": "home.py", "title": "Genel Bakış", "icon": ":material/dashboard:", "url_path": "", "group": "Çalışma Alanı"},
    {"file": "documents.py", "title": "Dokümanlar", "icon": ":material/description:", "url_path": "documents", "group": "Çalışma Alanı"},
    # ANALYSIS
    {"file": "citations.py", "title": "Atıf ve Kaynakça Denetimi", "icon": ":material/library_books:", "url_path": "audit", "group": "Analiz"},
    {"file": "apa_audit.py", "title": "Akademik Standartlar", "icon": ":material/fact_check:", "url_path": "apa-audit", "group": "Analiz"},
    {"file": "risk_map.py", "title": "Güvenilirlik ve Risk", "icon": ":material/shield:", "url_path": "risk-map", "group": "Analiz"},
    # DISCOVERY
    {"file": "literature.py", "title": "Literatür Keşfi", "icon": ":material/search:", "url_path": "literature", "group": "Keşif"},
    {"file": "ai_analysis.py", "title": "Yapay Zekâ", "icon": ":material/smart_toy:", "url_path": "ai-analysis", "group": "Keşif"},
    # SYSTEM
    {"file": "settings.py", "title": "Bilgiler", "icon": ":material/info:", "url_path": "settings", "group": "Sistem"},
]

_GROUP_ORDER = ["Çalışma Alanı", "Analiz", "Keşif", "Sistem"]


def _page_for(spec: dict) -> st.Page:
    kwargs = {"title": spec["title"], "icon": spec["icon"]}
    if spec["url_path"]:
        kwargs["url_path"] = spec["url_path"]
    return st.Page(str(PAGES_DIR / spec["file"]), **kwargs)


def build_pages() -> tuple[dict[str, st.Page], list[st.Page]]:
    """Build the single page registry (file-based pages).

    Returns (by_title, flat list). st.navigation and st.page_link both
    consume these same file-based pages.
    """
    by_title: dict[str, st.Page] = {}
    ordered: list[st.Page] = []
    for spec in PAGE_DEFINITIONS:
        page = _page_for(spec)
        by_title[spec["title"]] = page
        ordered.append(page)
    return by_title, ordered


def _render_grouped_nav(by_title: dict[str, st.Page]) -> None:
    """Grouped sidebar links. MUST run after st.navigation() (it
    registers the pages Streamlit validates links against)."""
    for group in _GROUP_ORDER:
        st.caption(group.upper())
        for spec in PAGE_DEFINITIONS:
            if spec.get("group") != group:
                continue
            st.page_link(by_title[spec["title"]])


def main() -> None:
    st.set_page_config(
        page_title="Akademik Zekâ Platformu",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    from pages._theme import apply_theme, render_brand

    apply_theme()

    by_title, ordered_pages = build_pages()

    # 1) Register routes FIRST.
    page = st.navigation(ordered_pages, position="hidden")

    # 2) THEN render grouped sidebar links to the registered pages.
    with st.sidebar:
        render_brand()
        st.divider()
        _render_grouped_nav(by_title)

    page.run()


if __name__ == "__main__":
    main()
