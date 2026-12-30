"""Seed the ISOLATED demo database with both demo papers (Stage 6, Step 3).

Safety contract:
* Uses ONLY data/demo/demo.db (via AIP_DATABASE_URL override inside the
  process; the default data/aip.db is never opened for writing here).
* Ingests clean_paper.pdf + flawed_paper.pdf and runs the full audit
  on each, so the presentation works offline against the seeded cache.
* Idempotent: re-running reuses ingested documents (SHA-256) and adds
  new audit runs only.

Run:  .venv/Scripts/python.exe scripts/seed_demo.py
Then: set AIP_DATABASE_URL to the demo DB and start the app:
  $env:AIP_DATABASE_URL = "sqlite:///data/demo/demo.db"
  .venv/Scripts/streamlit.exe run app.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEMO_DIR = ROOT / "data" / "demo"
DEMO_DB = DEMO_DIR / "demo.db"

# 1) Force the isolated demo database BEFORE any aip import caches a URL.
os.environ["AIP_DATABASE_URL"] = f"sqlite:///{DEMO_DB.as_posix()}"

# 2) Make the project root importable when executed directly
#    (python puts the script's directory, not the cwd, on sys.path).
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main() -> None:
    from aip import db as aip_db
    from aip.audit import service as audit_service
    from aip.documents import ingest

    DEMO_DIR.mkdir(parents=True, exist_ok=True)
    aip_db.init_db()
    session = aip_db.get_session_factory()()
    try:
        for name in ("clean_paper.pdf", "flawed_paper.pdf"):
            path = DEMO_DIR / name
            if not path.exists():
                raise SystemExit(
                    f"Missing {path}. Run scripts/make_demo_pdfs.py first."
                )
            result = ingest.ingest_upload(session, name, path.read_bytes())
            audit = audit_service.run_audit(session, result.document.id)
            print(
                f"{name}: status={audit.status} score={audit.total_score} "
                f"band={audit.band} findings={audit.finding_count} "
                f"evidence={audit.evidence_status}"
            )
    finally:
        session.close()
    print(f"Demo database ready: {DEMO_DB}")


if __name__ == "__main__":
    main()
