"""Synthetic PDF fixture + configuration + disabled-AI tests."""

from __future__ import annotations

from aip import config
from aip.ai_analysis.provider import DisabledProvider


def test_synthetic_pdfs_are_text_based(clean_pdf_bytes, flawed_pdf_bytes):
    import fitz

    for blob in (clean_pdf_bytes, flawed_pdf_bytes):
        doc = fitz.open(stream=blob, filetype="pdf")
        text = "".join(page.get_text() for page in doc)
        doc.close()
        assert "References" in text
        assert len(text) > 100


def test_clean_fixture_has_five_dois(clean_pdf_bytes):
    import fitz

    doc = fitz.open(stream=clean_pdf_bytes, filetype="pdf")
    text = "".join(page.get_text() for page in doc)
    doc.close()
    assert text.count("doi.org") == 5


def test_scoring_config_is_approved_set():
    weights = config.SCORING_CONFIG["weights"]
    assert weights["doi_metadata_conflict"] == 3
    assert weights["unmatched_citation"] == 2
    assert weights["doi_missing"] == 1
    assert "ai_analysis" not in weights  # AI never enters the numeric score
    assert config.SCORING_CONFIG["min_references_n"] == 5
    assert config.SCORING_CONFIG["min_coverage_low_confidence"] == 0.60
    assert config.SCORING_CONFIG["min_coverage_normal_confidence"] == 0.80


def test_ai_provider_disabled_in_alpha():
    provider = DisabledProvider()
    assert provider.is_configured() is False


_SECRET_PATTERNS = [
    # Vendor key shapes: prefix + long high-entropy tail (>= 20 chars).
    # Prefix-anchored, so ordinary words such as "risk-formula-v2" never match.
    r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}\b",          # OpenAI / Anthropic style
    r"\bsk_live_[A-Za-z0-9]{16,}\b",                      # Stripe-style live keys
    r"\bAKIA[0-9A-Z]{16}\b",                              # AWS access key id
    r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",  # PEM private keys
    r"\bghp_[A-Za-z0-9]{20,}\b",                          # GitHub personal tokens
    r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b",                  # Slack tokens
]


def _string_literals(source: str) -> list[str]:
    """Return every string literal in Python source via AST.

    Checking literals (not raw text) avoids false positives from
    comments and identifiers, e.g. the 'sk-' inside 'risk-formula-v2'.
    """
    import ast

    tree = ast.parse(source)
    return [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    ]


def test_no_secrets_hardcoded_in_config():
    # Precise secret detection: no string literal in config.py may look
    # like a real credential. The previous raw "sk-" substring check was
    # a false positive ("ri**sk-**formula-v2"); replaced, not removed.
    import inspect
    import re

    literals = _string_literals(inspect.getsource(config))
    for literal in literals:
        for pattern in _SECRET_PATTERNS:
            assert not re.search(pattern, literal), (
                f"Possible hardcoded secret matching {pattern!r} in config literal"
            )
    # And secrets must actually come from the environment:
    assert "environ" in inspect.getsource(config)


def test_secret_detector_catches_real_shapes():
    # Guard against the guard being weakened: the patterns above must
    # actually fire on representative credential-shaped strings.
    import re

    samples = [
        "sk-" + "a" * 24,
        "sk-proj-" + "B9" * 12,
        "AKIAIOSFODNN7EXAMPLE",
        "ghp_" + "x" * 36,
    ]
    for sample in samples:
        assert any(re.search(p, sample) for p in _SECRET_PATTERNS), sample
    # ...while benign config strings must not fire.
    for benign in ("risk-formula-v2", "scoring-v1", "sqlite:///", "OPENALEX_API_KEY"):
        assert not any(re.search(p, benign) for p in _SECRET_PATTERNS), benign
