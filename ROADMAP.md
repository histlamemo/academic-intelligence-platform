# Project Roadmap (authoritative)

> Single source of truth for stage/milestone numbering. Established by the
> read-only audit at the 183-test checkpoint. Historical claims below are
> limited to what repository evidence supports; anything not independently
> verified in the audit session is marked as such. Update this file (not
> chat summaries) when milestones complete.

## Current verified position

- **Canonical stage:** Stage 4 complete; Stage 5 (Risk Map + end-to-end)
  delivered within Stage 4 UI/e2e work. Stage 6 (freeze/Alpha) not started.
- **Test baseline:** 183/183 passing — *owner-reported* checkpoint at audit
  time; independent rerun pending in the audit session (classifier blocked).
- **Git:** branch/HEAD/cleanliness **not independently verified** in the
  audit session. Last observed HEAD before the audit: `f3bc91c`
  ("Stage 5 Milestone 1: end-to-end validation and integration tests",
  parallel-track label — see below).
- **Working tree at consolidation time:** contains uncommitted Milestone
  3–5 document-intelligence work (see completion log); commit by owner.

## Canonical stages 1–6

| Stage | Scope (from ARCHITECTURE.md) | Status |
|---|---|---|
| 1 | Architecture & planning (proposal v3 + corrections) | Complete (approved) |
| 2 | Skeleton, DB models, schemas/findings, risk foundation, Streamlit shell, local git | Complete |
| 3 | PDF extraction + literature clients (OpenAlex/Crossref) | Complete |
| 4 | Reference parsing/review, citation matching, APA subset, DOI verification, audit orchestration, UI | Complete |
| 5 | Risk Map page + end-to-end validation | Complete (delivered within Stage 4 UI and e2e validation work) |
| 6 | Freeze/tests (Jan 6–8), Alpha (Jan 8), final (Jan 11), demo (Jan 12) | **Not started** — next milestone |

## Parallel track: Document Intelligence (PDF Engine series)

A later work series reused "Milestone" numbers for document-processing
sub-work. These are **sub-milestones of Stages 3–4**, not canonical stages:

| Parallel label | Canonical fit | Delivered |
|---|---|---|
| Milestone 3: PDF Processing Engine | Stage 3 hardening | Metadata (title/author), conservative headings, empty→`failed`, engine tests |
| Milestone 4: Document Intelligence & Structural Analysis | Stage 3/4 document understanding | `aip/documents/structure.py`: TR/EN sections, nesting, types, heuristic confidence |
| Milestone 5: Document Intelligence Integration | Stage 3/4 integration | Structure on ingest (new + idempotent paths), Documents page structure section |

Historical note: "Stage 5 Milestone 1: End-to-End Validation" in earlier
instructions refers to canonical Stage 4/5 verification work — **not** AI.

## Subsystem status

**Fully implemented and tested**
- PDF ingestion/extraction (validation, limits, scanned/encrypted handling)
- Literature search + cache (OpenAlex/Crossref, merge-only upsert)
- DOI service and verification (verified / partial / unverified; network ≠ not-found)
- Reference extraction, citation extraction/matching (manual protection)
- APA 7 subset audit (confidence-gated, false-positive protections)
- Risk engine (8 approved categories; formula/weights unchanged)
- Audit orchestration (append-only runs, failed-run recording, rollback)
- Turkish UI (9 pages incl. audit screens and Risk Map)
- Structure analysis (compute-on-read over persisted pages)

**Partially implemented**
- Structure analysis is not persisted (recomputed per read) and has no
  dedicated page beyond the Documents structure section.
- `validate_config()` exists but is not surfaced in Settings.
- `managed_session()` exists; pages still use try/finally.
- OpenAlex keyless access: first-page results only (documented limitation).
- Failed runs are recorded but not shown in UI pickers.

**Deferred by approved decision**
- OCR for scanned PDFs (Alpha: rejected with explanation)
- Fuzzy citation matching beyond surname+year
- Full APA rule coverage; bounding-box evidence locations
- Paid AI provider in Alpha

**Not started**
- AI provider implementation (`AIProvider` protocol + disabled UI only;
  Gemini track — see below)
- Canonical Stage 6 freeze/release work
- This file's predecessor updates (done by this consolidation)

## AI integration track (separate, future)

AI was **not** canonical Stage 5. The approved plan: vendor-neutral
`AIProvider` protocol (exists), `DisabledProvider` (exists), real adapter
only in a future track with explicit owner approval, `.env` credentials,
clear notice + consent before any document text leaves the machine, and
AI observations never entering the numeric risk score. A Google AI
subscription does not imply API quota — billing to be verified at
integration time. No implementation exists today.

## Remaining Alpha release requirements (Stage 6)

1. Independent full-suite verification (183+ green, rerun by owner).
2. Demo data: one clean + one flawed sample paper end-to-end.
3. Freeze checklist run (Jan 6–8 window per original plan).
4. Live presentation rehearsal (Jan 12).

## Known limitations (current)

- Two-column/layout-garbled PDFs degrade extraction confidence (visible,
  never silent fabrication).
- Structure detection is conservative: unusual headings fall to `other`.
- Literature search pagination limited without an OpenAlex key.
- Doc headers in CLAUDE.md/README/ARCHITECTURE.md refreshed by this
  consolidation; deeper doc updates remain optional.

## Architectural decisions (standing)

- Risk scores are deterministic, explainable, evidence-based; missing DOI
  ≠ fake source; scores indicate citation/reference/formatting issues
  only — never overall academic quality.
- No LLM in deterministic verification; AI (when approved) is observational.
- Additive-only DB migrations; no schema changes without justification.
- Local-first; documents never sent to external services except DOI/
  bibliographic queries (and future AI only with explicit consent).

## Next planned milestone

**Canonical Stage 6 — Alpha Freeze & Release Readiness**
(docs verification, demo data, freeze checklist; no new features).

## Milestone completion log

Append one block per completed milestone. Never invent commits/dates.

```markdown
### YYYY-MM-DD — Stage N / Milestone M (phase P)
- Scope:
- Changed files:
- Tests: before -> after (command + result, who ran it)
- Git commit(s):
- Remaining limitations:
```

### Log (seeded from audited history; unverified items marked)

### Stage 1 — Architecture (approved v3)
- Tests: n/a (planning) · Commit: n/a

### Stage 2 — Skeleton & foundation
- Commit: `f579e1f` (owner-reported)

### Stage 3 — PDF + literature
- Tests/results: as reported during development (see git history)

### Stage 4 — Audit pipeline (Milestones 1–7 in-series)
- References → citations → DOI verification → APA → service → UI → reliability
- Tests: 58 → 135 during the series (owner-reported checkpoints)

### Stage 5 (canonical) — Risk Map + e2e validation
- Delivered within Stage 4 UI work + Stage-5-M1 e2e scenario suite
- Tests: 143 → 155 (owner-reported)

### Parallel: Document Intelligence M3–M5 (PDF Engine → Structure → Integration)
- Metadata/headings; `structure.py`; ingest integration
- Tests: 155 → 183 (owner-reported; rerun pending at consolidation)
- Commit: pending (owner)
