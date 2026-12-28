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
    "Ana Sayfa": "",
    "Akademik Literatür Taraması": "literature",
    "Doküman Analizi": "documents",
    "Akademik Standart Denetimi": "apa-audit",
    "Atıf ve Kaynakça Denetimi": "audit",
    "Yapay Zekâ Analizi": "ai-analysis",
    "Güvenilirlik ve Risk Haritası": "risk-map",
    "Analiz Geçmişi": "history",
    "Ayarlar": "settings",
}


def test_navigation_initializes_without_exception():
    # st.navigation validates URL-path uniqueness at construction time;
    # the /render collision raised StreamlitAPIException here.
    nav = st.navigation(app_module.build_pages(), position="hidden")
    assert nav is not None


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
    assert by_title["Ana Sayfa"] == ""


def test_every_definition_has_render_title_and_icon():
    for spec in app_module.PAGE_DEFINITIONS:
        assert callable(spec["render"])
        assert spec["title"].strip()
        assert spec["icon"]


def test_app_title_is_turkish():
    import pathlib

    src = pathlib.Path("app.py").read_text(encoding="utf-8")
    assert 'page_title="Akademik Zekâ Platformu"' in src
    assert 'st.title("Akademik Zekâ Platformu")' in src
