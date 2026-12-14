# AegisPlant AI — Migration Plan (Streamlit -> React.js + FastAPI + SQLite + Scikit-learn)

## 1. Objective
Migrate the existing Streamlit monolith (`app.py`) to a decoupled, production-ready web architecture serving **one unified public URL on Render**:
- **Frontend:** React.js (Vite SPA + Recharts visualizations)
- **API Layer:** Python FastAPI REST API + Pydantic v2 validation
- **Core Logic & ML:** Preserved `src/` modules (Scikit-learn, Statsmodels, NumPy, Pandas)
- **Database:** Preserved SQLite (`DatabaseManager` in `src/data/database.py`)
- **Single-URL Render Deployment:** FastAPI serves `/api/*` endpoints and mounts the built React bundle (`frontend/dist`) with SPA fallback to `index.html`.

## 2. Proposed Folder Structure
- `backend/`: FastAPI application (`main.py`, `routes.py`, `schemas.py`, `service.py`)
- `frontend/`: React + Vite SPA (`src/api.js`, `src/components/*`, `src/pages/*`)
- `src/`: Preserved business logic, ML models, SQLite persistence, report generator
- `tests/`: Preserved `test_platform.py` + new `test_api.py`
- `render.yaml`: Render single-URL Web Service configuration

## 3. Dependencies
- **Python Backend:** `fastapi`, `uvicorn[standard]`, `python-multipart`, `pydantic`, `pandas`, `numpy`, `scikit-learn`, `statsmodels`, `scipy`
- **React Frontend:** `react`, `react-dom`, `recharts`, `lucide-react`, `vite`, `@vitejs/plugin-react`

## 4. Risks & Mitigations
1. **Breaking existing ML/DB logic:** Mitigated by keeping `src/data/`, `src/ml/`, `src/engine/`, and `src/reports/` untouched in behavior and verifying with `tests/test_platform.py`.
2. **Thread safety & recomputation latency:** Mitigated with an in-memory pipeline cache (`PipelineService`) protected by `threading.RLock`, invalidated cleanly on DB mutations.
3. **JSON serialization of NumPy/Pandas types:** Mitigated by explicit helper converters turning `np.int64`/`np.float64`/`np.bool_`/`NaN` and DataFrames into clean JSON-safe Python primitives.
4. **Render single-URL routing vs `/api/*`:** Mitigated by registering all `/api/*` routes first and mounting static SPA assets + catch-all route last (excluding `/api`).
5. **Ephemeral Render filesystem:** Mitigated by `src/config.py` auto-seeding SQLite on startup and falling back to temp dir if needed.
6. **Premature deletion of Streamlit:** Mitigated by retaining `app.py` until all 9 React pages, FastAPI endpoints, API tests, and React build pass.
