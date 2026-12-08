# EBIAS - Enterprise Business Intelligence & AI Analytics System

Flask + pandas + scikit-learn + Plotly.js. All data lives in plain CSV files (`data/csv/`) you can edit by hand or in the in-app **CSV Manager**.

## Quick start

### Windows PowerShell
Run these commands from the project folder. If `.env` already exists, edit it instead of copying over it.
```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```
Configure a stable `FLASK_SECRET_KEY` in `.env`. Set `EBIAS_ADMIN_PASSWORD` if you want to use CSV Manager, then start the app:
```powershell
.\.venv\Scripts\python.exe run.py
```
Open `http://127.0.0.1:5000` in your browser. Keep the terminal open while using the app; press **Ctrl+C** there to stop it.

### macOS/Linux
```bash
python -m venv .venv
source .venv/bin/activate
cp .env.example .env
pip install -r requirements.txt
python scripts/generate_sample_data.py                 # optional: SYNTHETIC demo data (already included)
python run.py                                          # open http://127.0.0.1:5000
pytest                                                 # run tests
```
Docker: copy `.env.example` to `.env`, configure it, then run `docker compose up --build`.

The dashboard and analytics APIs are public and do not require an account. Set `EBIAS_ADMIN_PASSWORD` to enable and protect CSV Manager (login: any user name, that password); without it, CSV Manager endpoints are disabled. Do not expose this app publicly if its CSV data is confidential. Set `SESSION_COOKIE_SECURE=true` when deploying behind HTTPS.

## Structure
```
ebias/
  run.py  config.py  requirements.txt  Dockerfile  docker-compose.yml  .env.example
  app/            Flask app: routes.py (REST APIs), data_loader.py
  analytics/      kpis.py (P&L, KPIs)  forecasting.py  anomaly.py  inventory.py  assistant.py (AI agent)
  frontend/       templates/ (dashboard), static/css/ and static/js/ (dashboard UI)
  data/csv/       THE EDITABLE CSV FILES (+ README_CSV.md, _backups/)
  data/raw/       drop original downloads here (e.g. UCI Online Retail II)
  scripts/        generate_sample_data.py  import_online_retail.py
  db/schema.sql   optional PostgreSQL star schema (not wired in yet)
  tests/  powerbi/  notebooks/
```

## Changing CSV data later
1. **In the app:** CSV Manager -> pick a file -> edit cells / Add row -> Save changes. Problems are listed with row numbers.
2. **In Excel/VS Code:** edit `data/csv/<file>.csv` directly, or use *Replace with file* to upload (required columns are checked).
3. **Bigger files** (over 5,000 rows): Download -> edit -> upload. A backup of the previous version is always kept.
Use *Blank template* for the exact header of each file. Real UCI data: `python scripts/import_online_retail.py data/raw/online_retail_II.csv`.

## Financial rules
Net sales = gross - discounts - returns. Profit appears only when every sold product has a cost and expenses exist; otherwise it shows **N/A** with an explanation. Missing days are never plotted as zero. Demo costs are labelled synthetic.

## AI assistant
Business-data questions map to approved read-only tools (KPIs, compare periods, top/bottom, forecast, anomalies, inventory risk); no SQL, no writes. General questions are also supported when `GEMINI_API_KEY` or `OPENAI_API_KEY` is configured (see `.env.example`). General questions send only the question to the configured provider, not business data; analytics questions send verified tool results for wording.

## Security
Dashboard pages and analytics APIs are publicly accessible to anyone who can reach the server. CSV Manager requires `EBIAS_ADMIN_PASSWORD`; it is disabled when no password is configured. Exports neutralise spreadsheet formulas. Run behind HTTPS before any real deployment, and do not expose confidential CSV data publicly.

## Not built yet (from the proposal)
Roles and audit log, PostgreSQL loader, Power BI report, customer analytics (RFM/cohorts/churn), basket analysis, deep-learning forecasts, budget-vs-actual page. CSV files already contain the fields for these.
