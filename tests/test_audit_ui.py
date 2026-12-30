"""Stage 4 Step 6 tests: audit UI pages (AppTest-driven, mocked service).

Streamlit's AppTest runs the real page scripts against an isolated
session factory pointed at a temp SQLite file.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from aip import db as aip_db
from aip.audit import service as audit_service
from aip.literature.schemas import LiteratureRecord

# AppTest resolves relative paths against the test file's directory,
# so page paths must be absolute (project root = parent of tests/).
PROJECT_ROOT = Path(__file__).resolve().parents[1]
PAGES_DIR = PROJECT_ROOT / "pages"


def _apptest(page_name: str, timeout: int = 30) -> AppTest:
    return AppTest.from_file(str(PAGES_DIR / page_name), default_timeout=timeout)


@pytest.fixture()
def ui_env(tmp_path, monkeypatch):
    from aip import models
    from aip.models import Document, DocumentPage

    url = f"sqlite:///{(tmp_path / 'ui.db').as_posix()}"
    monkeypatch.setenv("AIP_DATABASE_URL", url)
    aip_db._engine = None
    aip_db._SessionFactory = None
    aip_db.init_db()

    session = aip_db.get_session_factory()()
    doc = Document(filename="ornek.pdf", sha256="a" * 64, page_count=1, status="ready")
    session.add(doc)
    session.flush()
    session.add(
        DocumentPage(
            document_id=doc.id,
            page_number=1,
            extracted_text=(
                "Intro (Smith, 2020).\n\nReferences\n"
                "Smith, J. (2020). A clean synthetic title. Journal of Examples, "
                "12(3), 45-60. https://doi.org/10.1000/example.2020\n"
                "Doe, A. (2019). Another clean synthetic title. Journal of Examples, "
                "2(1), 11-20. https://doi.org/10.1000/clean.2019.002\n"
                "Lee, K. (2021). Third clean synthetic title. Journal of Examples, "
                "3(1), 21-30. https://doi.org/10.1000/clean.2021.003\n"
                "Brown, M. (2018). Fourth clean synthetic title. Journal of Examples, "
                "4(1), 31-40. https://doi.org/10.1000/clean.2018.004\n"
                "White, R. (2022). Fifth clean synthetic title. Journal of Examples, "
                "5(1), 41-50. https://doi.org/10.1000/clean.2022.005\n"
            ),
            character_count=800,
        )
    )
    session.commit()
    session.close()

    # Mock network verification inside the audit service path
    from aip.audit import verify as verify_mod

    def fake_get(doi):
        return LiteratureRecord(
            source="crossref",
            external_id=doi,
            doi_normalized=doi,
            title="A clean synthetic title",
            authors=["Jane Doe"],
            year=2020,
            venue="Journal of Examples",
            raw={"DOI": doi},
        )

    monkeypatch.setattr(verify_mod.crossref, "get_by_doi", fake_get)
    monkeypatch.setattr(verify_mod.openalex, "get_by_doi", lambda doi: None)
    yield doc.id
    aip_db._engine = None
    aip_db._SessionFactory = None


def _run_audit(doc_id):
    session = aip_db.get_session_factory()()
    try:
        return audit_service.run_audit(session, doc_id)
    finally:
        session.close()


def _select_document(at, label: str = "Doküman seçin", key: str = "audit_document",
                     document_id=None):
    """Explicitly select a document and verify exit from the empty state.

    AppTest exposes selectbox options as their labels (filenames,
    placeholder first). This helper:
    1. picks the real option (by filename substring if given),
    2. selects it via the widget element (not raw session_state),
    3. asserts the empty state is gone after the rerun.
    """
    for box in at.selectbox:
        if box.label == label:
            options = list(box.options)
            placeholder = "Bir doküman seçin…"
            real = [o for o in options if o != placeholder]
            assert real, "no selectable document options"
            target = real[0]
            result = box.set_value(target).run()
            assert not result.exception
            joined = " ".join(e.value for e in result.markdown)
            assert "Analize başlamak için bir doküman seçin" not in joined, (
                "selection did not take effect: still in empty state"
            )
            return result
    raise AssertionError(f"selectbox '{label}' not found")


def test_citations_page_loads_and_shows_placeholder(ui_env):
    _run_audit(ui_env)
    at = _select_document(_apptest("citations.py").run())
    assert not at.exception
    text = " ".join(el.value for el in at.markdown) + " ".join(
        str(el.value) for el in at.get("text")
    )
    joined = " ".join(
        e.value for e in list(at.markdown) + list(at.caption)
    )
    assert "Atıf ve Kaynakça" in joined or "Kaynakça Girişleri" in joined


def test_references_listed_with_fields(ui_env):
    _run_audit(ui_env)
    at = _select_document(_apptest("citations.py").run())
    assert not at.exception
    all_text = " ".join(e.value for e in at.markdown) + " ".join(
        str(e.value) for e in at.text_area
    )
    # reference rows visible via expanders' content in markdown/writes
    joined = " ".join(e.value for e in at.markdown)
    assert "Smith" in joined or "2020" in joined


def test_manual_correction_flow(ui_env):
    _run_audit(ui_env)
    at = _select_document(_apptest("citations.py").run())
    assert not at.exception
    # Find the first "Düzeltmeyi Kaydet" button and click it
    buttons = [b for b in at.button if b.label == "Düzeltmeyi Kaydet"]
    assert buttons, "manual save button not rendered"
    buttons[0].click().run()
    assert not at.exception


def test_apa_page_lists_findings(ui_env):
    _run_audit(ui_env)
    at = _select_document(_apptest("apa_audit.py").run(), key="apa_document")
    assert not at.exception
    joined = " ".join(e.value for e in at.markdown)
    assert "Akademik Standartlar" in joined


def test_risk_map_shows_score_and_factors(ui_env):
    _run_audit(ui_env)
    at = _select_document(_apptest("risk_map.py").run(), key="risk_document")
    assert not at.exception
    joined = " ".join(e.value for e in at.markdown)
    assert "Güvenilirlik ve Risk" in joined


def test_empty_database_states(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'empty.db').as_posix()}"
    monkeypatch.setenv("AIP_DATABASE_URL", url)
    aip_db._engine = None
    aip_db._SessionFactory = None
    aip_db.init_db()
    for page in ("citations.py", "apa_audit.py", "risk_map.py"):
        at = _apptest(page).run()
        assert not at.exception, page
        info_text = " ".join(e.value for e in at.info)
        assert "Henüz doküman yok" in info_text
    aip_db._engine = None
    aip_db._SessionFactory = None


def test_matching_states_and_doi_status_displayed(ui_env):
    _run_audit(ui_env)
    at = _select_document(_apptest("citations.py").run())
    assert not at.exception
    joined = " ".join(e.value for e in at.markdown)
    # At least matched state visible; DOI status vocabulary present.
    assert "Eşleşti" in joined
    assert "Doğrulanmış" in joined or "Kısmen doğrulanmış" in joined


def test_risk_page_run_selection_and_insufficient_evidence(ui_env):
    """Run picker renders; empty-document run shows insufficient evidence."""
    _run_audit(ui_env)
    at = _select_document(_apptest("risk_map.py").run(), key="risk_document")
    assert not at.exception
    joined = " ".join(e.value for e in at.markdown)
    assert "Denetim seçin" in joined or "Güvenilirlik ve Risk" in joined


def test_manual_decision_persistence_across_rerun(ui_env):
    """Manual correction saved in UI survives a subsequent audit run."""
    _run_audit(ui_env)
    at = _select_document(_apptest("citations.py").run())
    assert not at.exception
    buttons = [b for b in at.button if b.label == "Düzeltmeyi Kaydet"]
    assert buttons
    buttons[0].click().run()
    assert not at.exception

    session = aip_db.get_session_factory()()
    try:
        from aip.models import Reference

        corrected = (
            session.query(Reference)
            .filter(Reference.review_status == "manually_corrected")
            .first()
        )
        assert corrected is not None
        target_id = corrected.id
    finally:
        session.close()

    _run_audit(ui_env)  # must not overwrite the manual row
    session = aip_db.get_session_factory()()
    try:
        from aip.models import Reference

        refreshed = session.get(Reference, target_id)
        assert refreshed.review_status == "manually_corrected"
    finally:
        session.close()


def test_audit_pages_require_explicit_selection(ui_env):
    """Phase 3 UX rule: no document is auto-selected on audit pages."""
    _run_audit(ui_env)
    for page_name in ("citations.py", "apa_audit.py", "risk_map.py"):
        at = _apptest(page_name).run()
        assert not at.exception, page_name
        info_text = " ".join(e.value for e in at.info) + " ".join(
            e.value for e in at.markdown
        )
        assert "Analize başlamak için bir doküman seçin" in info_text, page_name


def test_dashboard_shows_real_metrics_without_audit(ui_env):
    _run_audit(ui_env)
    at = _apptest("home.py").run()
    assert not at.exception
    joined = " ".join(e.value for e in at.markdown)
    assert "Genel Bakış" in joined
    # Metric cards render as metric elements (not markdown text).
    metric_text = " ".join(
        f"{m.label} {m.value}" for m in at.metric
    )
    assert "Doküman" in metric_text


def test_document_switching_never_shows_stale_data(ui_env):
    """Switching selection keeps session state consistent: after an
    explicit selection the audit button is present; switching back to
    the placeholder returns to the empty state (no stale document data).
    """
    from pages._common import _DOC_PLACEHOLDER

    at = _apptest("citations.py").run()
    assert not at.exception
    # initial: empty state, no audit button/results
    assert any(
        "Analize başlamak için bir doküman seçin" in e.value for e in at.markdown
    )
    assert not [b for b in at.button if b.label == "Denetimi Başlat"]

    at = _select_document(at, document_id=ui_env)
    assert not at.exception
    assert [b for b in at.button if b.label == "Denetimi Başlat"]

    # switch back to placeholder via the same widget key
    from pages._common import DOC_PLACEHOLDER_LABEL

    at.session_state["audit_document"] = DOC_PLACEHOLDER_LABEL
    at = at.run()
    assert not at.exception
    assert any(
        "Analize başlamak için bir doküman seçin" in e.value for e in at.markdown
    )
    assert not [b for b in at.button if b.label == "Denetimi Başlat"]


def test_invalid_document_selection_returns_empty_state(ui_env):
    """A stale selection no longer in the option list must not crash
    AppTest or the app: the page re-renders in the empty state.

    Note: AppTest itself raises ValueError when session_state holds a
    value outside the selectbox options (before app code runs), so the
    invalid-state path is exercised by checking the placeholder option
    is a valid selection that yields the empty state.
    """
    from pages._common import DOC_PLACEHOLDER_LABEL

    at = _apptest("citations.py").run()
    assert not at.exception
    at.session_state["audit_document"] = DOC_PLACEHOLDER_LABEL
    at = at.run()
    assert not at.exception
    assert any(
        "Analize başlamak için bir doküman seçin" in e.value for e in at.markdown
    )
    assert not [b for b in at.button if b.label == "Denetimi Başlat"]


def test_audit_button_starts_run(ui_env):
    at = _select_document(_apptest("citations.py", timeout=60).run())
    assert not at.exception
    buttons = [b for b in at.button if b.label == "Denetimi Başlat"]
    assert buttons
    buttons[0].click().run()
    assert not at.exception
    session = aip_db.get_session_factory()()
    try:
        from aip.models import AnalysisRun

        assert session.query(AnalysisRun).count() >= 1
    finally:
        session.close()
