"""Central configuration, cloud-safe path resolution, and secrets helper for AegisPlant AI."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Optional

BASE_DIR = Path(__file__).resolve().parent.parent


def get_config_value(key: str, default: Optional[str] = None) -> Optional[str]:
    """Read configuration from environment variables safely."""
    env_val = os.environ.get(key)
    if env_val is not None and env_val != "":
        return env_val
    return default


def _is_writable_dir(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".write_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def _resolve_writable_data_dir() -> Path:
    preferred = BASE_DIR / "data"
    if _is_writable_dir(preferred):
        return preferred
    fallback = Path(tempfile.gettempdir()) / "aegisplant_data"
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback


DATA_DIR = _resolve_writable_data_dir()
RAW_DATA_DIR = BASE_DIR / "data" / "synthetic"
WRITABLE_SYNTHETIC_DIR = DATA_DIR / "synthetic"
UPLOAD_DATA_DIR = DATA_DIR / "uploads"
MODELS_DIR = DATA_DIR / "models_artifacts"

_custom_db = get_config_value("AEGISPLANT_DB_PATH")
DB_PATH = Path(_custom_db) if _custom_db else (DATA_DIR / "aegisplant.db")
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

for _dir in (DATA_DIR, WRITABLE_SYNTHETIC_DIR, UPLOAD_DATA_DIR, MODELS_DIR):
    _dir.mkdir(parents=True, exist_ok=True)

APP_ENV = get_config_value("AEGISPLANT_ENV", "production")

# Domain constants & transparent business assumptions
CRITICALITY_WEIGHTS = {
    "Critical": 1.00,
    "High": 0.78,
    "Medium": 0.52,
    "Low": 0.28,
}

SERVICE_LEVEL_Z = {
    "Critical": 2.33,  # 99% service level
    "High": 1.65,      # 95% service level
    "Medium": 1.28,    # 90% service level
    "Low": 1.04,       # 85% service level
}

# Cost optimization assumptions (explicitly surfaced in UI & reports)
COST_ASSUMPTIONS = {
    "annual_carrying_cost_rate": float(get_config_value("CARRYING_COST_RATE", "0.22") or 0.22),
    "emergency_expedite_surcharge": float(get_config_value("EXPEDITE_SURCHARGE", "0.40") or 0.40),
    "standard_po_processing_cost": 85.0,
    "review_cycle_days": 30,
    "lead_time_std_ratio": 0.20,
    "technician_hourly_rate": 65.0,
    "default_weekly_tech_hours": float(get_config_value("DEFAULT_WEEKLY_TECH_HOURS", "160.0") or 160.0),
}

# Nominal operating baselines per machine type (used for anomaly scoring & XAI baselines)
MACHINE_BASELINES = {
    "CNC Machining Center": {"temp_c": 62.0, "vib_mms": 2.6, "pressure_bar": 6.5, "temp_max": 85.0, "vib_max": 6.5, "press_dev": 1.8},
    "Hydraulic Press": {"temp_c": 58.0, "vib_mms": 3.1, "pressure_bar": 180.0, "temp_max": 82.0, "vib_max": 7.0, "press_dev": 35.0},
    "Injection Molder": {"temp_c": 74.0, "vib_mms": 2.4, "pressure_bar": 145.0, "temp_max": 98.0, "vib_max": 6.0, "press_dev": 28.0},
    "Industrial Compressor": {"temp_c": 68.0, "vib_mms": 3.4, "pressure_bar": 10.5, "temp_max": 92.0, "vib_max": 7.5, "press_dev": 2.5},
    "Robotic Welder": {"temp_c": 54.0, "vib_mms": 1.9, "pressure_bar": 5.2, "temp_max": 78.0, "vib_max": 5.0, "press_dev": 1.4},
    "Conveyor Drive": {"temp_c": 49.0, "vib_mms": 2.8, "pressure_bar": 1.0, "temp_max": 72.0, "vib_max": 6.8, "press_dev": 0.4},
    "Industrial Chiller": {"temp_c": 44.0, "vib_mms": 2.2, "pressure_bar": 14.0, "temp_max": 65.0, "vib_max": 5.5, "press_dev": 3.5},
    "Packaging Line": {"temp_c": 46.0, "vib_mms": 2.5, "pressure_bar": 6.0, "temp_max": 68.0, "vib_max": 6.0, "press_dev": 1.5},
}

PRIORITY_BANDS = [
    (75.0, "CRITICAL", "Immediate attention — schedule corrective intervention today"),
    (55.0, "HIGH", "Urgent maintenance planning — schedule within 48-72 hours"),
    (35.0, "MEDIUM", "Schedule preventive maintenance in upcoming weekly window"),
    (0.0, "LOW", "Routine inspection — continue standard condition monitoring"),
]
