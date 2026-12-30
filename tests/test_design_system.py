"""Phase 2 design-system regression tests.

Guards the dark token contract: the streamlit theme config and the
_shared token module must stay dark, consistent, and free of pure
black / light surfaces. Presentation only — no audit logic tested here.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_streamlit_theme_is_dark():
    text = (ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8")
    assert 'backgroundColor = "#0B1120"' in text
    assert 'secondaryBackgroundColor = "#151F32"' in text
    assert 'primaryColor = "#638BFF"' in text
    assert 'textColor = "#E8EDF7"' in text
    assert "#000000" not in text.upper().replace("#000", "#000") or "#000000" not in text


def test_theme_tokens_are_dark_and_consistent():
    from pages._theme import (
        BACKGROUND,
        CARD_BG,
        DANGER,
        PRIMARY,
        SUCCESS,
        TEXT,
        WARNING,
    )
    from pages._theme import badge, fmt_score, humanize_skipped

    assert BACKGROUND == "#0B1120"
    assert CARD_BG == "#151F32"
    assert PRIMARY == "#638BFF"
    assert SUCCESS == "#35C995"
    assert WARNING == "#F5B84B"
    assert DANGER == "#F16C78"
    assert TEXT == "#E8EDF7"
    # No pure black / light surfaces in the core tokens
    for value in (BACKGROUND, CARD_BG, PRIMARY, SUCCESS, WARNING, DANGER, TEXT):
        assert value.upper() not in {"#000000", "#FFFFFF"}


def test_theme_helpers_behavior_unchanged():
    from pages._theme import badge, fmt_score, humanize_skipped

    assert fmt_score(17.129629, 1) == "17.1"
    assert fmt_score(None) == "—"
    assert 'background:#F16C78' in badge("Yüksek", "#F16C78")
    friendly = humanize_skipped(["ref:6 alan 'year' atlandı (düşük güven)"])
    assert friendly and "ref:" not in friendly[0]
