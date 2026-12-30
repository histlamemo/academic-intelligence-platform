# Architecture (final approved v3 — includes all corrections)

Source of truth: Stage 1 Final Proposal v3, approved risk-formula
correction (category-specific denominators, coverage definitions) and
the per-unit maximum severity clarification
(`mean_item_severity_points`).

## Stack

Python 3.12, Streamlit, SQLite + SQLAlchemy, PyMuPDF, Pandas, Plotly,
Pydantic, pytest. HTTP via stdlib `urllib` (timeouts, polite-pool
`mailto`/API key, response validation, graceful errors). No `httpx`
unless a concrete need is approved.

## Modules

1. Literature search (OpenAlex/Crossref) — Stage 3
2. PDF/document analysis (text PDFs only; scanned rejected) — Stage 3
3. APA 7 auditing (deterministic) — Stage 4
4. Citation/bibliography verification — Stage 4
5. AI-assisted analysis — protocol only in Alpha (disabled); observations
   never enter the numeric score; no paid provider without approval.
6. Risk mapping — `aip/risk/scoring.py` (Stage 2 foundation, tested)

## Risk formula

Per category c with weight w_c, eligible E_c, checked D_c, distinct
affected units a_c, and mean_item_severity_points s̄_c (mean over affected
units of each unit's maximum severity; info excluded):

    contribution_c = w_c * (a_c / D_c) * (s̄_c / 3)
    Score = 100 * Σ contribution_c / Σ w_c (included categories)

Guaranteed in [0, 100] because a_c ≤ D_c. Coverage = D_c / E_c per
category; headline evidence coverage = minimum across included
categories. N ≥ 5 and coverage ≥ 0.60 required to present a band;
≥ 0.80 for normal confidence. Weights/bands/thresholds are initial
configurable heuristics, not validated standards. The score indicates
detected citation/reference/formatting issues only — never overall
academic quality or scientific validity. DOI missing, DOI not found/
unverified, and DOI metadata conflict are distinct categories; only a
genuine conflict gets high severity. Crossref absence is never proof a
source is fabricated.

## Stages

Authoritative status lives in ROADMAP.md. Summary:

- Stage 2: skeleton, DB models, schemas/findings, risk foundation,
  Streamlit shell, tests, local git. (Complete)
- Stage 3: PDF extraction + literature clients. (Complete)
- Stage 4: reference parsing/review, citation matching, APA subset,
  DOI verification, audit orchestration, UI. (Complete)
- Stage 5: Risk Map page + end-to-end validation. (Complete — delivered
  within Stage 4 UI/e2e work)
- Stage 6: freeze/tests (Jan 6–8), Alpha Jan 8, final Jan 11, demo Jan 12.
  (Not started — next milestone)
