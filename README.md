# Academic Intelligence Platform

Local, AI-assisted academic research, analysis, and auditing platform
(Python 3.12 + Streamlit + SQLite). Main original feature: an
explainable Academic Reliability and Risk Map driven by stored,
evidence-based findings — never by LLM-invented scores.

Stages 1-5 complete (see ROADMAP.md): PDF ingestion/extraction,
literature search (OpenAlex/Crossref), reference/citation audit with
DOI verification, APA subset checks, explainable risk scoring,
document-structure analysis, and the full Turkish Streamlit UI.
Next: Stage 6 Alpha freeze. AI analysis remains a disabled protocol
(disabled by design in Alpha).

## Setup (Windows, PowerShell)

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

## Run

```powershell
streamlit run app.py
```

## Test

```powershell
pytest
```

See ROADMAP.md for the authoritative roadmap and docs/ARCHITECTURE.md for the approved design.
