# AegisPlant AI — Spare Parts Demand & Maintenance Prioritization Planner

An industry-grade, explainable AI manufacturing decision-support platform built for the **TCS Industry Challenge** using **React.js + Python FastAPI + SQLite + Scikit-learn**, configured to deploy as **one unified public website URL on Render**.

---

## Technology Stack
- **Frontend:** React.js (`frontend/` — Vite + Recharts + Lucide icons)
- **Backend & REST API:** Python FastAPI + Uvicorn (`backend/`)
- **AI/ML & Analytics:** Scikit-learn, Statsmodels, Pandas, NumPy (`src/ml/`, `src/engine/`)
- **Database:** SQLite (`src/data/database.py`)

---

## Key Features (All 9 Modules)
1. **Executive Dashboard:** Live KPIs, stock vs AI demand vs ROP charts, asset risk vs downtime scatter, plant-wide 6-month forecast trend, urgent queues.
2. **Asset & Machine Health:** 16-machine registry, filtering/search, 90-day sensor telemetry chart, work order history, live sensor logging, and asset registration.
3. **Smart Spare Parts Inventory:** Stock tracking, status/category filtering, consumption/receipt logging, and part registration.
4. **AI Demand Forecasting:** Out-of-time 6-month benchmark (`Gradient Boosting`, `Random Forest`, `Ridge`, `Holt-Winters`), 6-month CI trajectories, permutation importance, and 5-question XAI.
5. **Predictive Maintenance:** Chronological time-split calibrated classifiers (`Logistic Regression`, `Random Forest`, `Gradient Boosting`), confusion matrix, fleet risk table, and sensor-level XAI.
6. **Maintenance Prioritization:** Auditable `0–100` multi-factor score decomposition with live weekly technician hour capacity constraints.
7. **Reorder & Cost Optimizer:** Criticality-scaled Safety Stock, Reorder Points, shortage/reorder dates, persisted manager PO approvals (Accept/Modify/Reject), carrying vs expedite/downtime savings, and supply risk matrix.
8. **What-If Simulator & AI Assistant:** Stress-test vendor delays, demand surges, sudden breakdowns, inventory shocks, and technician limits + grounded natural-language Q&A.
9. **Data Upload, Reports & TCS Brief:** Schema-validated CSV upload, CSV templates, synthetic reset, downloadable Markdown/CSV reports, and TCS presentation brief.

---

## Project Structure
```text
├── backend/
│   ├── main.py              # FastAPI app, CORS & unified React SPA static serving
│   ├── routes.py            # /api/* REST endpoints
│   ├── schemas.py           # Pydantic v2 validation models
│   └── service.py           # Thread-safe ML pipeline cache
├── frontend/
│   ├── package.json         # React.js, Vite, Recharts, Lucide
│   ├── vite.config.js       # Dev proxy /api -> :8000, builds to frontend/dist
│   └── src/                 # App shell, API client, shared components & 9 pages
├── src/
│   ├── config.py            # Cloud-safe relative paths & env config
│   ├── data/                # Synthetic generator, SQLite DB & causal preprocessing
│   ├── ml/                  # Demand forecaster & predictive maintenance models
│   ├── engine/              # Prioritizer, inventory optimizer, what-if & assistant
│   └── reports/             # Executive Markdown report generator
├── tests/
│   ├── test_platform.py     # ML, SQLite & business logic tests
│   └── test_api.py          # FastAPI REST API & SPA serving tests
├── render.yaml              # Render single-URL Web Service blueprint
├── requirements.txt         # Production Python dependencies
└── requirements-dev.txt     # Includes pytest for testing
```

---

## Run Locally

1. **Install Python dependencies:**
   ```bash
   pip install -r requirements-dev.txt
   ```
2. **Install & build the React frontend:**
   ```bash
   cd frontend
   npm install
   npm run build
   cd ..
   ```
3. **Run all automated tests:**
   ```bash
   pytest -v
   ```
4. **Run in Production Mode (Single URL on port 8000):**
   ```bash
   uvicorn backend.main:app --host 0.0.0.0 --port 8000
   ```
   Open `http://127.0.0.1:8000` (API docs available at `http://127.0.0.1:8000/docs`).
5. **Or run in Hot-Reload Dev Mode (two terminals):**
   - Terminal 1: `uvicorn backend.main:app --reload --port 8000`
   - Terminal 2: `npm --prefix frontend run dev` -> open `http://localhost:5173`

---

## Deploy to Render as ONE Public Website URL

1. **Push your project to GitHub:**
   ```bash
   git add .
   git commit -m "Migrate AegisPlant AI to React + FastAPI + SQLite + Scikit-learn"
   git push -u origin main
   ```
2. **Deploy on Render:**
   - Sign in at [render.com](https://render.com) with GitHub.
   - Click **New +** -> **Blueprint** (to use `render.yaml` automatically) **OR** click **New +** -> **Web Service** and connect your GitHub repository with:
     - **Runtime:** `Python 3` (make sure Node.js is available in Render's native Python environment — Render's Python runtime includes Node/npm, or use `render.yaml`)
     - **Build Command:** `pip install -r requirements.txt && npm --prefix frontend install && npm --prefix frontend run build`
     - **Start Command:** `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`
     - **Health Check Path:** `/api/health`
3. Render builds the React app into `frontend/dist` and starts FastAPI on `$PORT`, serving both the React UI and `/api/*` endpoints from **one single `https://<your-app>.onrender.com` URL**.
