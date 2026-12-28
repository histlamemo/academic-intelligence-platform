# Academic Intelligence Platform

Local, AI-assisted academic research, analysis, and auditing platform
(Python 3.12 + Streamlit + SQLite). Main original feature: an
explainable Academic Reliability and Risk Map driven by stored,
evidence-based findings — never by LLM-invented scores.

Stage 2 (current): project skeleton, database models, shared Finding
contract, tested risk-scoring foundation, Streamlit navigation shell,
local Git. Feature modules are intentionally not implemented yet.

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

See docs/ARCHITECTURE.md for the approved design and stage plan.
