"""Regression tests: navigation paths must never collide on /render.

Original bug: passing callables to st.Page derives the URL path from the
callable's __name__; every page module defines render(), so all pages
collided at /render. Fix: explicit url_path per page.

st.Page.url_path cannot be read outside a Streamlit script run, so the
uniqueness/labels test validates app.PAGE_DEFINITIONS (plain data that
app.build_pages() materializes) instead of Page objects. No exception
is suppressed: if the definitions collide, the assertions fail loudly.
UI labels are Turkish (approved localization); identifiers stay English.
"""

from __future__ import annotations

import streamlit as st

import app as app_module

EXPECTED_PATHS = {
    "Genel Bakış": "",
    "Literatür Keşfi": "literature",
    "Dokümanlar": "documents",
    "Akademik Standartlar": "apa-audit",
    "Atıf ve Kaynakça Denetimi": "audit",
    "Yapay Zekâ": "ai-analysis",
    "Güvenilirlik ve Risk": "risk-map",
    "Bilgiler": "settings",
}

EXPECTED_GROUPS = {
    "Genel Bakış": "Çalışma Alanı",
    "Dokümanlar": "Çalışma Alanı",
    "Atıf ve Kaynakça Denetimi": "Analiz",
    "Akademik Standartlar": "Analiz",
    "Güvenilirlik ve Risk": "Analiz",
    "Literatür Keşfi": "Keşif",
    "Yapay Zekâ": "Keşif",
    "Bilgiler": "Sistem",
}


def test_navigation_initializes_without_exception():
    # st.navigation validates URL-path uniqueness at construction time;
    # the /render collision raised StreamlitAPIException here.
    _by_title, ordered = app_module.build_pages()
    nav = st.navigation(ordered, position="hidden")
    assert nav is not None


def test_grouped_nav_links_use_registered_pages():
    """Regression: sidebar links must be st.Page objects, never callables.

    Passing home.render (a function) to st.page_link crashed the real
    app with TypeError while AppTest stayed green. The grouped nav must
    link the exact objects build_pages() registered for routing.
    """
    by_title, ordered = app_module.build_pages()
    assert set(by_title.keys()) == {s["title"] for s in app_module.PAGE_DEFINITIONS}
    # Same objects: the sidebar links must BE the registered pages.
    # NOTE: st.Page properties (e.g. .title) raise outside a script run
    # on this Streamlit version, so identity/type checks only are used.
    assert len(by_title) == len(ordered)
    for title, page in by_title.items():
        assert isinstance(page, st.Page)
        assert any(candidate is page for candidate in ordered)
    # _render_grouped_nav must not raise in a script context substitute:
    # verify it only references registered titles (source-level guard).
    import pathlib

    src = pathlib.Path("app.py").read_text(encoding="utf-8")
    assert "st.page_link(by_title[spec[\"title\"]])" in src
    assert "spec[\"render\"]" not in src  # file-based pages only
    assert 'st.Page(str(PAGES_DIR / spec["file"])' in src
    # Runtime-order guard: st.navigation must be called BEFORE any
    # st.page_link, otherwise Streamlit raises StreamlitAPIException
    # at startup ("The page is a callable, but a file-based page ...
    # is registered"). This exact crash shipped once; keep it locked.
    nav_pos = src.index("st.navigation(")
    link_pos = src.index("st.page_link(")
    assert nav_pos < link_pos, "st.navigation must precede st.page_link"


def test_url_paths_are_unique_and_as_expected():
    definitions = app_module.PAGE_DEFINITIONS
    paths = [spec["url_path"] for spec in definitions]
    assert len(paths) == len(set(paths)), f"duplicate paths: {paths}"
    assert "render" not in paths  # the original collision path
    by_title = {spec["title"]: spec["url_path"] for spec in definitions}
    assert by_title == EXPECTED_PATHS
    # Exactly one default (root) page, and it is the first entry.
    assert paths.count("") == 1
    assert definitions[0]["url_path"] == ""
    assert by_title["Genel Bakış"] == ""
    # Phase 3: grouped navigation; Analysis History removed from the UI
    # (its data/services remain intact — only registration is gone).
    assert "history" not in paths
    assert "Analiz Geçmişi" not in by_title
    groups = {spec["title"]: spec.get("group") for spec in definitions}
    assert groups == EXPECTED_GROUPS


def test_every_definition_has_file_title_and_icon():
    from pathlib import Path

    for spec in app_module.PAGE_DEFINITIONS:
        # File-based registration: every spec must point at a real file.
        assert (app_module.PAGES_DIR / spec["file"]).is_file(), spec["file"]
        assert spec["title"].strip()
        assert spec["icon"]


def test_app_title_is_turkish():
    import pathlib

    src = pathlib.Path("app.py").read_text(encoding="utf-8")
    assert 'page_title="Akademik Zekâ Platformu"' in src
    # Phase 2: the duplicated st.title is gone; branding lives in the
    # sidebar (render_brand) and each page renders its own heading.
    assert 'st.title("Akademik Zekâ Platformu")' not in src
    assert "render_brand()" in src
    theme_src = pathlib.Path("pages/_theme.py").read_text(encoding="utf-8")
    assert "Akademik Zekâ Platformu" in theme_src
