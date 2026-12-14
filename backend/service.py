"""Thread-safe pipeline service bridging SQLite, Scikit-learn ML, and FastAPI routes."""

from __future__ import annotations

import math
import threading
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import pandas as pd

from src.config import COST_ASSUMPTIONS, DB_PATH
from src.data.database import DatabaseManager
from src.engine.inventory_optimizer import optimize_inventory_and_costs
from src.engine.prioritizer import compute_maintenance_priorities
from src.ml.demand_forecaster import train_and_forecast_demand
from src.ml.predictive_maintenance import train_and_predict_maintenance


def to_python_scalar(val: Any) -> Any:
    """Convert NumPy/Pandas scalars and NaNs into JSON-safe native Python types."""
    if val is None:
        return None
    if isinstance(val, (list, tuple)):
        return [to_python_scalar(v) for v in val]
    if isinstance(val, dict):
        return {str(k): to_python_scalar(v) for k, v in val.items()}
    if isinstance(val, (np.bool_, bool)):
        return bool(val)
    if isinstance(val, (np.integer,)):
        return int(val)
    if isinstance(val, (np.floating, float)):
        f = float(val)
        return None if (math.isnan(f) or math.isinf(f)) else f
    if isinstance(val, pd.Timestamp):
        return val.isoformat()
    if isinstance(val, np.ndarray):
        return [to_python_scalar(v) for v in val.tolist()]
    try:
        if pd.isna(val):
            return None
    except (TypeError, ValueError):
        pass
    return val


def df_to_records(df: pd.DataFrame) -> List[Dict[str, Any]]:
    """Serialize a Pandas DataFrame to a list of JSON-safe dicts."""
    if df is None or df.empty:
        return []
    records: List[Dict[str, Any]] = []
    for row in df.to_dict(orient="records"):
        records.append({k: to_python_scalar(v) for k, v in row.items()})
    return records


def serialize_explanation(exp: Dict[str, Any]) -> Dict[str, Any]:
    """Convert XAI explanation dictionary (including nested contributions DataFrame) to JSON."""
    out: Dict[str, Any] = {}
    for k, v in exp.items():
        if isinstance(v, pd.DataFrame):
            out[k] = df_to_records(v)
        else:
            out[k] = to_python_scalar(v)
    return out


class PipelineService:
    """Stateful, thread-safe orchestrator caching ML & optimization bundles per data version."""

    def __init__(self, db_path: Path = DB_PATH) -> None:
        self.db = DatabaseManager(db_path=db_path)
        self.db.seed_synthetic_data(force=False)
        self._lock = threading.RLock()
        self._data_version = 0
        self._cache: Dict[float, Dict[str, Any]] = {}

    @property
    def data_version(self) -> int:
        return self._data_version

    def invalidate(self) -> None:
        with self._lock:
            self._data_version += 1
            self._cache.clear()

    def get_state(self, weekly_tech_hours: float = COST_ASSUMPTIONS["default_weekly_tech_hours"]) -> Dict[str, Any]:
        tech_key = round(float(weekly_tech_hours), 1)
        with self._lock:
            if tech_key in self._cache:
                return self._cache[tech_key]

            data = self.db.load_all()
            provenance = self.db.get_provenance()
            is_synth = self.db.has_synthetic_data()

            demand_bundle = train_and_forecast_demand(
                data["historical_demand"],
                data["spare_parts"],
                data["production_schedules"],
            )
            pm_bundle = train_and_predict_maintenance(
                data["sensor_readings"],
                data["machines"],
            )
            inv_bundle = optimize_inventory_and_costs(
                spare_parts=data["spare_parts"],
                machines=data["machines"],
                next_month_forecasts=demand_bundle.next_month_forecasts,
                historical_demand=data["historical_demand"],
                reorder_decisions=data["reorder_decisions"],
                forecast_rmse=demand_bundle.best_metrics["RMSE"],
            )
            priorities = compute_maintenance_priorities(
                machine_predictions=pm_bundle.machine_predictions,
                spare_parts=data["spare_parts"],
                work_orders=data["work_orders"],
                weekly_tech_hours=tech_key,
            )

            state = {
                "data_version": self._data_version,
                "weekly_tech_hours": tech_key,
                "data": data,
                "provenance": provenance,
                "is_synthetic": is_synth,
                "demand": demand_bundle,
                "pm": pm_bundle,
                "inv": inv_bundle,
                "priorities": priorities,
            }
            self._cache[tech_key] = state
            return state
