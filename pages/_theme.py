"""Shared design system — Dark Academic Intelligence (Phase 2).

Tokens + presentation primitives only. No audit logic lives here;
pages read persisted rows and render through these components.

Palette (owner-approved, directive §3.1):
  background  #0B1120   sidebar #0D1526   card #151F32   elevated #1C2940
  primary     #638BFF   purple #9B87F5   cyan #52C7E8
  success     #35C995   warning #F5B84B   danger #F16C78
  text        #E8EDF7   secondary #9BAAC1   muted #71819A
  border      #27364E

Confidence values shown anywhere are heuristic indicators, not
calibrated probabilities and never AI-authorship probabilities.
"""

from __future__ import annotations

import streamlit as st

# --- Color tokens ---------------------------------------------------------
BG = "#0B1120"
SIDEBAR_BG = "#0D1526"
CARD_BG = "#151F32"
ELEVATED = "#1C2940"
PRIMARY = "#638BFF"
PURPLE = "#9B87F5"
CYAN = "#52C7E8"
SUCCESS = "#35C995"
WARNING = "#F5B84B"
DANGER = "#F16C78"
TEXT = "#E8EDF7"
SECONDARY_TEXT = "#9BAAC1"
MUTED = "#71819A"
LINE = "#27364E"

# Backward-compatible aliases used by earlier pages.
BACKGROUND = BG
SURFACE = CARD_BG
NAVY = PRIMARY
SECONDARY = PRIMARY
INK = TEXT
SEAL_RED = DANGER

SEVERITY_COLORS = {
    "info": MUTED,
    "low": WARNING,
    "medium": "#E8933C",
    "high": DANGER,
}

STATUS_COLORS = {
    "verified_match": SUCCESS,
    "checked_not_found": DANGER,
    "not_checked": WARNING,
    "not_applicable": MUTED,
    "manually_reviewed": PRIMARY,
}

MATCH_COLORS = {
    "matched": SUCCESS,
    "uncertain": WARNING,
    "unmatched": DANGER,
    "manually_verified": PRIMARY,
    "manually_rejected": MUTED,
}

BAND_COLORS = {
    "low": SUCCESS,
    "moderate": WARNING,
    "high": DANGER,
}

# --- Typography / spacing tokens ------------------------------------------
FONT_FAMILY = "'Inter', 'Segoe UI', system-ui, -apple-system, sans-serif"
RADIUS_CARD = "12px"
RADIUS_CONTROL = "8px"


def apply_theme() -> None:
    """Inject the global dark design-system CSS. Called once from app.main()."""
    st.markdown(
        f"""
        <style>
        .stApp {{
            background: {BG};
            color: {TEXT};
            font-family: {FONT_FAMILY};
        }}
        section[data-testid="stSidebar"] {{
            background: {SIDEBAR_BG};
            border-right: 1px solid {LINE};
        }}
        /* Force the dark canvas: some Streamlit builds keep a light
           app background despite config.toml (user's OS/browser theme
           can override), so the surface is pinned here. */
        .stApp, [data-testid="stAppViewContainer"], .main .block-container {{
            background: {BG} !important;
            color: {TEXT} !important;
        }}
        [data-testid="stHeader"] {{ background: transparent; }}
        section[data-testid="stSidebar"] * {{ color: {TEXT}; }}
        section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"][aria-current="page"] {{
            background: {ELEVATED};
            border: 1px solid {LINE};
        }}
        h1, h2, h3 {{ color: {TEXT} !important; letter-spacing: -0.01em; }}
        p, li {{ color: {SECONDARY_TEXT}; }}
        small, .stCaption, [data-testid="stCaptionContainer"] p {{
            color: {MUTED} !important;
        }}
        section[data-testid="stSidebar"] [data-testid="stSidebarNav"] {{
            padding-top: 0.5rem;
        }}
        section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"] {{
            border-radius: 8px;
        }}
        .aip-brand {{
            font-size: 1.08rem; font-weight: 700; color: {TEXT};
            line-height: 1.2; margin-bottom: 0.15rem;
            letter-spacing: -0.01em;
        }}
        .aip-brand-sub {{ color: {SECONDARY_TEXT}; font-size: 0.8rem; line-height: 1.45; }}
        .aip-card {{
            background: {CARD_BG};
            border: 1px solid {LINE};
            border-radius: {RADIUS_CARD};
            padding: 1rem 1.25rem;
            margin-bottom: 1rem;
        }}
        .aip-elevated {{
            background: {ELEVATED};
            border: 1px solid {LINE};
            border-radius: {RADIUS_CARD};
            padding: 1rem 1.25rem;
            margin-bottom: 1rem;
        }}
        .aip-badge {{
            display: inline-block;
            padding: 0.12rem 0.6rem;
            border-radius: 999px;
            font-size: 0.72rem;
            font-weight: 600;
            color: #0B1120;
            vertical-align: middle;
            line-height: 1.35;
        }}
        .aip-muted {{ color: {SECONDARY_TEXT}; font-size: 0.85rem; }}
        div[data-testid="stMetric"] {{
            background: {CARD_BG};
            border: 1px solid {LINE};
            border-radius: {RADIUS_CARD};
            padding: 0.85rem 1rem;
        }}
        div[data-testid="stMetric"] label {{ color: {SECONDARY_TEXT} !important; }}
        div[data-testid="stMetric"] [data-testid="stMetricValue"] {{ color: {TEXT} !important; }}
        .stButton > button {{
            border-radius: {RADIUS_CONTROL};
            font-weight: 600;
            border: 1px solid {LINE};
            background: {ELEVATED};
            color: {TEXT};
        }}
        .stButton > button:hover {{ border-color: {PRIMARY}; color: {TEXT}; }}
        .stButton > button[kind="primary"] {{
            background: {PRIMARY}; border-color: {PRIMARY}; color: #0B1120;
        }}
        .stButton > button:focus-visible,
        a:focus-visible, button:focus-visible {{
            outline: 2px solid {CYAN};
            outline-offset: 2px;
        }}
        div[data-testid="stExpander"] {{
            background: {CARD_BG};
            border: 1px solid {LINE};
            border-radius: {RADIUS_CARD};
            margin-bottom: 0.5rem;
        }}
        /* Inside expanders, Streamlit adds large default gaps between
           paragraphs/list items — tighten so grouped findings stay
           on one screen instead of scrolling endlessly (owner UAT). */
        div[data-testid="stExpander"] .stMarkdown p,
        div[data-testid="stExpander"] .stMarkdown li {{
            margin-bottom: 0.05rem !important;
            line-height: 1.35 !important;
        }}
        div[data-testid="stExpander"] hr {{ margin: 0.3rem 0 !important; }}
        div[data-testid="stExpander"] > div:first-child {{ gap: 0.15rem !important; }}
        div[data-testid="stDataFrame"], div[data-testid="stTable"] {{
            border: 1px solid {LINE};
            border-radius: {RADIUS_CARD};
            overflow: hidden;
        }}
        /* Text inputs / selectboxes / file uploader: ensure dark field
           surfaces stay readable regardless of Streamlit defaults. */
        .stTextInput input, .stNumberInput input, .stTextArea textarea {{
            background: {ELEVATED} !important;
            color: {TEXT} !important;
            border: 1px solid {LINE} !important;
        }}
        [data-testid="stFileUploaderDropzone"] {{
            background: {ELEVATED} !important;
            border: 1px dashed {LINE} !important;
            border-radius: {RADIUS_CARD};
            color: {TEXT} !important;
        }}
        [data-testid="stFileUploaderDropzone"] * {{ color: {TEXT} !important; }}
        @media (max-width: 768px) {{
            .aip-card, .aip-elevated {{ padding: 0.75rem 0.9rem; }}
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_brand() -> None:
    """Sidebar brand header (top, structured). Called from app.main()."""
    st.markdown(
        f'<div class="aip-brand">Akademik Zekâ Platformu</div>'
        f'<div class="aip-brand-sub">Akademik belge denetimi ve güvenilirlik analizi</div>',
        unsafe_allow_html=True,
    )


def page_header(title: str, description: str | None = None) -> None:
    """Standard page heading. Uses markdown (AppTest-inspectable) and
    replaces any duplicate app-level title on content pages."""
    st.markdown(f"# {title}")
    if description:
        st.caption(description)


# --- Monochrome Material-style sidebar icons -------------------------------
# Streamlit's st.Page icon expects an emoji or a Material symbol name
# (e.g. ":material/home:"). Material symbols render in one consistent
# style/color family — replacing the mixed-color emoji set (owner UAT).
ICONS = {
    "dashboard": ":material/dashboard:",
    "documents": ":material/description:",
    "citations": ":material/library_books:",
    "standards": ":material/fact_check:",
    "risk": ":material/shield:",
    "literature": ":material/search:",
    "ai": ":material/smart_toy:",
    "info": ":material/info:",
}


def empty_state(title: str, hint: str | None = None) -> None:
    """Consistent empty state for unselected/empty selections."""
    st.markdown(
        f'<div class="aip-card"><strong>{title}</strong>'
        + (f'<div class="aip-muted">{hint}</div>' if hint else "")
        + "</div>",
        unsafe_allow_html=True,
    )


def badge(text: str, color: str) -> str:
    """HTML badge snippet (render via st.markdown(..., unsafe_allow_html=True))."""
    return f'<span class="aip-badge" style="background:{color}">{text}</span>'


def severity_badge(severity: str, label: str) -> str:
    return badge(label, SEVERITY_COLORS.get(severity, MUTED))


def status_badge(status: str, label: str) -> str:
    return badge(label, STATUS_COLORS.get(status, MUTED))


def match_badge(status: str, label: str) -> str:
    return badge(label, MATCH_COLORS.get(status, MUTED))


def band_badge(band: str | None, label: str) -> str:
    if not band:
        return badge(label, MUTED)
    return badge(label, BAND_COLORS.get(band, MUTED))


def fmt_score(value, digits: int = 1) -> str:
    """Scores are shown with one decimal (UAT decision)."""
    if value is None:
        return "—"
    return f"{float(value):.{digits}f}"


def fmt_score_of_100(value) -> str:
    """Present a score explicitly on a 0-100 scale (owner UAT).

    The stored score is already 0-100; this only clarifies the scale
    and uses a comma decimal separator, e.g. '14,7 / 100'.
    """
    if value is None:
        return "—"
    return f"{float(value):.1f}".replace(".", ",") + " / 100"


def band_explanation(band: str | None) -> str:
    """One-line meaning of a band, for display next to the score."""
    return {
        "low": "Düşük risk: tespit edilen sorun az; yine de bulgulara göz atın.",
        "moderate": "Orta risk: belirgin sorunlar var; bulguları gözden geçirin.",
        "high": "Yüksek risk: çok sayıda sorun tespit edildi; düzeltme önerilir.",
    }.get(band or "", "Grup belirtilmemiş (kanıt yetersiz olabilir).")


def fmt_confidence(value) -> str:
    if value is None:
        return "—"
    return f"{float(value):.2f}"


def humanize_skipped(skipped: list[str]) -> list[str]:
    """Translate technical coverage notes into plain Turkish.

    Input items look like: ref:6 alan 'year' atlandı (düşük güven)
    Output: one friendly summary line per field group.
    """
    if not skipped:
        return []
    fields: set[str] = set()
    for item in skipped:
        if "'" in item:
            fields.add(item.split("'")[1])
    field_names = {
        "year": "yıl",
        "authors": "yazar",
        "title": "başlık",
        "doi": "DOI",
    }
    human = [field_names.get(f, f) for f in sorted(fields)]
    joined = ", ".join(human) if human else "bazı alanlar"
    return [
        f"Bazı kaynakça alanları ({joined}) güvenle çıkarılamadığı için "
        "bu girişlerde biçim denetimi uygulanmadı; eksik alanlar "
        "ihlal sayılmadı."
    ]
