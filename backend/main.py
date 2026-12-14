"""FastAPI application entrypoint serving /api/* and React SPA on one URL."""

from __future__ import annotations

import sys
from contextlib import asynccontextmanager
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.routes import router as api_router
from backend.service import PipelineService
from src.config import DB_PATH, get_config_value

FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"


def create_app(db_path: Path = DB_PATH) -> FastAPI:
    svc = PipelineService(db_path=db_path)

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI):
        # Warm up ML pipeline on startup so first user request is fast
        svc.get_state()
        yield

    app = FastAPI(
        title="AegisPlant AI REST API",
        description="AI-Based Spare Parts Demand and Maintenance Prioritization Planner",
        version="2.0.0",
        lifespan=lifespan,
    )
    app.state.pipeline_service = svc

    allowed_origins_raw = get_config_value(
        "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8000"
    )
    allowed_origins = [o.strip() for o in allowed_origins_raw.split(",") if o.strip()]

    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(api_router)

    # Serve built React.js SPA from the same Render URL when frontend/dist exists
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

    dist_resolved = FRONTEND_DIST.resolve()

    @app.get("/", include_in_schema=False)
    def serve_spa_root():
        index_file = FRONTEND_DIST / "index.html"
        if index_file.exists():
            return FileResponse(str(index_file))
        return {
            "service": "AegisPlant AI API",
            "docs": "/docs",
            "note": "React production bundle not built yet. Run 'npm run build' in frontend/.",
        }

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa_fallback(full_path: str):
        if full_path.startswith("api/") or full_path == "api":
            raise HTTPException(status_code=404, detail="API route not found.")
        candidate = (FRONTEND_DIST / full_path).resolve()
        if candidate.is_relative_to(dist_resolved) and candidate.is_file():
            return FileResponse(str(candidate))
        index_file = FRONTEND_DIST / "index.html"
        if index_file.exists():
            return FileResponse(str(index_file))
        raise HTTPException(status_code=404, detail="Frontend build not found.")

    return app


app = create_app()
