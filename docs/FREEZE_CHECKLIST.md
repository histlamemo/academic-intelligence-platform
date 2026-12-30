# Alpha Freeze Checklist (Canonical Stage 6)

Freeze window: Jan 6–8, 2027 · Final delivery: Jan 11, 2027 · Live demo: Jan 12, 2027.
Source of truth for numbering: [../ROADMAP.md](../ROADMAP.md).

## Pre-freeze verification

- [ ] Full suite green on a clean rerun (record command + result in ROADMAP log)
- [ ] `git status` reviewed; no unintended files (`.env`, DBs, PDFs excluded)
- [ ] `validate_config()` returns no issues
- [ ] App starts (`streamlit run app.py`); all 9 pages render (Turkish UI)

## Demo readiness

- [ ] Demo PDFs generated: `scripts/make_demo_pdfs.py` → `data/demo/*.pdf`
- [ ] Demo DB seeded: `scripts/seed_demo.py` (isolated `data/demo/demo.db`)
- [ ] Production DB untouched by demo: hash/`data/aip.db` unchanged
- [ ] Walkthrough rehearsed offline (cache-first DOI; ≤10 min)
- [ ] Clean paper: Low band expected · Flawed paper: findings visible
      (unmatched, duplicate, orphan, DOI unverified/missing)

## Freeze rules

- [ ] No new features after freeze; fixes only, each with a test
- [ ] No schema changes; risk weights/formula untouched
- [ ] ROADMAP.md completion log updated with verified results only

## Sign-off

- [ ] Owner review of this checklist
- [ ] Owner commit of release state
- Alpha-ready = suite green + demo verified + this checklist signed.
