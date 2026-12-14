"""SQLite persistence layer and CSV ingestion for AegisPlant AI."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Tuple

import pandas as pd

from src.config import DB_PATH, WRITABLE_SYNTHETIC_DIR
from src.data.synthetic_generator import generate_all_synthetic_data

REQUIRED_SCHEMAS: Dict[str, List[str]] = {
    "machines": [
        "machine_id", "machine_name", "machine_type", "production_line",
        "criticality", "downtime_cost_per_hr", "installation_date",
        "operating_hours", "temperature_c", "vibration_mms", "pressure_bar",
        "last_maintenance_date", "previous_failures", "est_repair_hours",
    ],
    "spare_parts": [
        "part_id", "part_name", "category", "machine_id",
        "available_quantity", "min_stock_level", "historical_avg_monthly",
        "unit_price", "supplier_name", "vendor_lead_time_days",
    ],
    "historical_demand": [
        "month", "part_id", "part_name", "machine_id", "machine_criticality",
        "quantity_consumed", "operating_hours_month", "breakdown_count",
        "pm_count", "plant_utilization_pct", "seasonal_index",
        "vendor_lead_time_days", "actual_delivery_days",
    ],
    "work_orders": [
        "work_order_id", "created_date", "machine_id", "part_id",
        "order_type", "failure_mode", "parts_used", "downtime_hours",
        "labor_hours", "status",
    ],
    "sensor_readings": [
        "reading_date", "machine_id", "machine_type", "temperature_c",
        "vibration_mms", "pressure_bar", "operating_hours_cum",
        "days_since_last_pm", "cumulative_failures", "failure_within_14d",
    ],
    "production_schedules": [
        "month", "plant_utilization_pct", "shift_count",
        "planned_output_units", "seasonal_index", "scheduled_pm_events",
        "is_forecast_horizon",
    ],
}


class DatabaseManager:
    """Thread-safe SQLite database manager for manufacturing data and decisions."""

    def __init__(self, db_path: Path = DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 30000;")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS machines (
                    machine_id TEXT PRIMARY KEY,
                    machine_name TEXT NOT NULL,
                    machine_type TEXT NOT NULL,
                    production_line TEXT NOT NULL,
                    criticality TEXT NOT NULL,
                    downtime_cost_per_hr REAL NOT NULL,
                    installation_date TEXT NOT NULL,
                    operating_hours REAL NOT NULL,
                    temperature_c REAL NOT NULL,
                    vibration_mms REAL NOT NULL,
                    pressure_bar REAL NOT NULL,
                    last_maintenance_date TEXT NOT NULL,
                    previous_failures INTEGER NOT NULL,
                    est_repair_hours REAL NOT NULL DEFAULT 4.0,
                    is_synthetic INTEGER NOT NULL DEFAULT 1
                );

                CREATE TABLE IF NOT EXISTS spare_parts (
                    part_id TEXT PRIMARY KEY,
                    part_name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    machine_id TEXT NOT NULL,
                    available_quantity INTEGER NOT NULL,
                    min_stock_level INTEGER NOT NULL,
                    historical_avg_monthly REAL NOT NULL,
                    unit_price REAL NOT NULL,
                    supplier_name TEXT NOT NULL,
                    vendor_lead_time_days INTEGER NOT NULL,
                    is_synthetic INTEGER NOT NULL DEFAULT 1
                );

                CREATE TABLE IF NOT EXISTS historical_demand (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    month TEXT NOT NULL,
                    part_id TEXT NOT NULL,
                    part_name TEXT NOT NULL,
                    machine_id TEXT NOT NULL,
                    machine_criticality TEXT NOT NULL,
                    quantity_consumed INTEGER NOT NULL,
                    operating_hours_month REAL NOT NULL,
                    breakdown_count INTEGER NOT NULL,
                    pm_count INTEGER NOT NULL,
                    plant_utilization_pct REAL NOT NULL,
                    seasonal_index REAL NOT NULL,
                    vendor_lead_time_days INTEGER NOT NULL,
                    actual_delivery_days INTEGER NOT NULL,
                    is_synthetic INTEGER NOT NULL DEFAULT 1
                );

                CREATE TABLE IF NOT EXISTS work_orders (
                    work_order_id TEXT PRIMARY KEY,
                    created_date TEXT NOT NULL,
                    machine_id TEXT NOT NULL,
                    part_id TEXT NOT NULL,
                    order_type TEXT NOT NULL,
                    failure_mode TEXT NOT NULL,
                    parts_used INTEGER NOT NULL,
                    downtime_hours REAL NOT NULL,
                    labor_hours REAL NOT NULL,
                    status TEXT NOT NULL,
                    is_synthetic INTEGER NOT NULL DEFAULT 1
                );

                CREATE TABLE IF NOT EXISTS sensor_readings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    reading_date TEXT NOT NULL,
                    machine_id TEXT NOT NULL,
                    machine_type TEXT NOT NULL,
                    temperature_c REAL NOT NULL,
                    vibration_mms REAL NOT NULL,
                    pressure_bar REAL NOT NULL,
                    operating_hours_cum REAL NOT NULL,
                    days_since_last_pm INTEGER NOT NULL,
                    cumulative_failures INTEGER NOT NULL,
                    failure_within_14d INTEGER NOT NULL DEFAULT 0,
                    is_synthetic INTEGER NOT NULL DEFAULT 1
                );

                CREATE TABLE IF NOT EXISTS production_schedules (
                    month TEXT PRIMARY KEY,
                    plant_utilization_pct REAL NOT NULL,
                    shift_count INTEGER NOT NULL,
                    planned_output_units INTEGER NOT NULL,
                    seasonal_index REAL NOT NULL,
                    scheduled_pm_events INTEGER NOT NULL,
                    is_forecast_horizon INTEGER NOT NULL DEFAULT 0,
                    is_synthetic INTEGER NOT NULL DEFAULT 1
                );

                CREATE TABLE IF NOT EXISTS reorder_decisions (
                    part_id TEXT PRIMARY KEY,
                    decision TEXT NOT NULL,
                    recommended_qty INTEGER NOT NULL,
                    approved_qty INTEGER NOT NULL,
                    notes TEXT DEFAULT '',
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS dataset_provenance (
                    table_name TEXT PRIMARY KEY,
                    source_type TEXT NOT NULL,
                    row_count INTEGER NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )

    def is_seeded(self) -> bool:
        with self.connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM machines").fetchone()
            return bool(row and row["cnt"] > 0)

    def seed_synthetic_data(self, force: bool = False, seed: int = 42) -> Dict[str, int]:
        """Populate database with synthetic datasets if empty or force=True."""
        if self.is_seeded() and not force:
            return self.get_table_counts()

        datasets = generate_all_synthetic_data(
            output_dir=WRITABLE_SYNTHETIC_DIR, seed=seed, save_csv=True
        )
        now_iso = datetime.now().isoformat(timespec="seconds")

        with self.connect() as conn:
            for tbl in (
                "machines",
                "spare_parts",
                "historical_demand",
                "work_orders",
                "sensor_readings",
                "production_schedules",
            ):
                conn.execute(f"DELETE FROM {tbl}")
                df = datasets[tbl]
                df.to_sql(tbl, conn, if_exists="append", index=False)
                conn.execute(
                    """
                    INSERT OR REPLACE INTO dataset_provenance (table_name, source_type, row_count, updated_at)
                    VALUES (?, 'synthetic', ?, ?)
                    """,
                    (tbl, len(df), now_iso),
                )
            if force:
                conn.execute("DELETE FROM reorder_decisions")
        return self.get_table_counts()

    def get_table_counts(self) -> Dict[str, int]:
        counts: Dict[str, int] = {}
        with self.connect() as conn:
            for tbl in REQUIRED_SCHEMAS:
                cnt = conn.execute(f"SELECT COUNT(*) AS cnt FROM {tbl}").fetchone()["cnt"]
                counts[tbl] = int(cnt)
        return counts

    def get_provenance(self) -> pd.DataFrame:
        with self.connect() as conn:
            return pd.read_sql_query("SELECT * FROM dataset_provenance ORDER BY table_name", conn)

    def has_synthetic_data(self) -> bool:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM dataset_provenance WHERE source_type = 'synthetic'"
            ).fetchone()
            return bool(row and row["cnt"] > 0)

    def load_table(self, table_name: str) -> pd.DataFrame:
        if table_name not in REQUIRED_SCHEMAS and table_name != "reorder_decisions":
            raise ValueError(f"Unsupported table: {table_name}")
        with self.connect() as conn:
            return pd.read_sql_query(f"SELECT * FROM {table_name}", conn)

    def load_all(self) -> Dict[str, pd.DataFrame]:
        return {
            "machines": self.load_table("machines"),
            "spare_parts": self.load_table("spare_parts"),
            "historical_demand": self.load_table("historical_demand"),
            "work_orders": self.load_table("work_orders"),
            "sensor_readings": self.load_table("sensor_readings"),
            "production_schedules": self.load_table("production_schedules"),
            "reorder_decisions": self.load_table("reorder_decisions"),
        }

    # --- Module 2: Machine Management ---
    def upsert_machine(self, machine: dict) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO machines (
                    machine_id, machine_name, machine_type, production_line,
                    criticality, downtime_cost_per_hr, installation_date,
                    operating_hours, temperature_c, vibration_mms, pressure_bar,
                    last_maintenance_date, previous_failures, est_repair_hours, is_synthetic
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(machine_id) DO UPDATE SET
                    machine_name=excluded.machine_name,
                    machine_type=excluded.machine_type,
                    production_line=excluded.production_line,
                    criticality=excluded.criticality,
                    downtime_cost_per_hr=excluded.downtime_cost_per_hr,
                    installation_date=excluded.installation_date,
                    operating_hours=excluded.operating_hours,
                    temperature_c=excluded.temperature_c,
                    vibration_mms=excluded.vibration_mms,
                    pressure_bar=excluded.pressure_bar,
                    last_maintenance_date=excluded.last_maintenance_date,
                    previous_failures=excluded.previous_failures,
                    est_repair_hours=excluded.est_repair_hours,
                    is_synthetic=excluded.is_synthetic
                """,
                (
                    machine["machine_id"],
                    machine["machine_name"],
                    machine["machine_type"],
                    machine["production_line"],
                    machine["criticality"],
                    float(machine["downtime_cost_per_hr"]),
                    machine["installation_date"],
                    float(machine["operating_hours"]),
                    float(machine["temperature_c"]),
                    float(machine["vibration_mms"]),
                    float(machine["pressure_bar"]),
                    machine["last_maintenance_date"],
                    int(machine["previous_failures"]),
                    float(machine.get("est_repair_hours", 4.0)),
                    int(machine.get("is_synthetic", 0)),
                ),
            )

    def append_sensor_reading(self, machine_id: str, temp_c: float, vib_mms: float, pressure_bar: float, op_hours: float) -> None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT machine_type, last_maintenance_date, previous_failures FROM machines WHERE machine_id = ?",
                (machine_id,),
            ).fetchone()
            if not row:
                raise ValueError(f"Unknown machine_id: {machine_id}")
            today_str = datetime.now().date().isoformat()
            last_pm = datetime.fromisoformat(row["last_maintenance_date"]).date()
            days_since_pm = max(0, (datetime.now().date() - last_pm).days)
            conn.execute(
                """
                UPDATE machines
                SET temperature_c = ?, vibration_mms = ?, pressure_bar = ?, operating_hours = ?
                WHERE machine_id = ?
                """,
                (temp_c, vib_mms, pressure_bar, op_hours, machine_id),
            )
            conn.execute(
                """
                INSERT INTO sensor_readings (
                    reading_date, machine_id, machine_type, temperature_c, vibration_mms,
                    pressure_bar, operating_hours_cum, days_since_last_pm, cumulative_failures,
                    failure_within_14d, is_synthetic
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0)
                """,
                (
                    today_str, machine_id, row["machine_type"], temp_c, vib_mms,
                    pressure_bar, op_hours, days_since_pm, row["previous_failures"],
                ),
            )

    # --- Module 3: Spare Parts Inventory Management ---
    def upsert_spare_part(self, part: dict) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO spare_parts (
                    part_id, part_name, category, machine_id, available_quantity,
                    min_stock_level, historical_avg_monthly, unit_price,
                    supplier_name, vendor_lead_time_days, is_synthetic
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(part_id) DO UPDATE SET
                    part_name=excluded.part_name,
                    category=excluded.category,
                    machine_id=excluded.machine_id,
                    available_quantity=excluded.available_quantity,
                    min_stock_level=excluded.min_stock_level,
                    historical_avg_monthly=excluded.historical_avg_monthly,
                    unit_price=excluded.unit_price,
                    supplier_name=excluded.supplier_name,
                    vendor_lead_time_days=excluded.vendor_lead_time_days,
                    is_synthetic=excluded.is_synthetic
                """,
                (
                    part["part_id"],
                    part["part_name"],
                    part["category"],
                    part["machine_id"],
                    int(part["available_quantity"]),
                    int(part["min_stock_level"]),
                    float(part["historical_avg_monthly"]),
                    float(part["unit_price"]),
                    part["supplier_name"],
                    int(part["vendor_lead_time_days"]),
                    int(part.get("is_synthetic", 0)),
                ),
            )

    def adjust_part_stock(self, part_id: str, delta_qty: int, reason: str = "Manual adjustment") -> int:
        """Adjust spare part inventory (positive for receipt, negative for consumption)."""
        with self.connect() as conn:
            row = conn.execute(
                "SELECT available_quantity, machine_id, part_name FROM spare_parts WHERE part_id = ?",
                (part_id,),
            ).fetchone()
            if not row:
                raise ValueError(f"Unknown part_id: {part_id}")
            new_qty = max(0, int(row["available_quantity"]) + int(delta_qty))
            conn.execute(
                "UPDATE spare_parts SET available_quantity = ? WHERE part_id = ?",
                (new_qty, part_id),
            )
            if delta_qty < 0:
                wo_id = f"WO-USE-{datetime.now().strftime('%Y%m%d%H%M%S')}"
                conn.execute(
                    """
                    INSERT INTO work_orders (
                        work_order_id, created_date, machine_id, part_id, order_type,
                        failure_mode, parts_used, downtime_hours, labor_hours, status, is_synthetic
                    ) VALUES (?, ?, ?, ?, 'Usage', ?, ?, 0.0, 1.0, 'Completed', 0)
                    """,
                    (wo_id, datetime.now().date().isoformat(), row["machine_id"], part_id, reason, abs(int(delta_qty))),
                )
            return new_qty

    # --- Module 7: Persist Reorder Decisions ---
    def save_reorder_decision(
        self, part_id: str, decision: str, recommended_qty: int, approved_qty: int, notes: str = ""
    ) -> None:
        if decision not in ("Pending", "Accepted", "Modified", "Rejected"):
            raise ValueError(f"Invalid decision: {decision}")
        now_iso = datetime.now().isoformat(timespec="seconds")
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO reorder_decisions (part_id, decision, recommended_qty, approved_qty, notes, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(part_id) DO UPDATE SET
                    decision=excluded.decision,
                    recommended_qty=excluded.recommended_qty,
                    approved_qty=excluded.approved_qty,
                    notes=excluded.notes,
                    updated_at=excluded.updated_at
                """,
                (part_id, decision, int(recommended_qty), int(approved_qty), notes, now_iso),
            )

    # --- Section 5: CSV Upload & Schema Validation ---
    def ingest_uploaded_csv(self, table_name: str, df: pd.DataFrame) -> Tuple[bool, str]:
        """Validate and replace a dataset table from an uploaded production CSV."""
        if table_name not in REQUIRED_SCHEMAS:
            return False, f"Unsupported target table '{table_name}'."

        required_cols = REQUIRED_SCHEMAS[table_name]
        missing = [c for c in required_cols if c not in df.columns]
        if missing:
            return False, f"CSV missing required columns for {table_name}: {', '.join(missing)}"
        if df.empty:
            return False, "Uploaded CSV contains 0 rows."

        clean_df = df[required_cols].copy()
        clean_df["is_synthetic"] = 0
        now_iso = datetime.now().isoformat(timespec="seconds")

        with self.connect() as conn:
            conn.execute(f"DELETE FROM {table_name}")
            clean_df.to_sql(table_name, conn, if_exists="append", index=False)
            conn.execute(
                """
                INSERT OR REPLACE INTO dataset_provenance (table_name, source_type, row_count, updated_at)
                VALUES (?, 'uploaded_csv', ?, ?)
                """,
                (table_name, len(clean_df), now_iso),
            )
        return True, f"Successfully imported {len(clean_df)} real records into '{table_name}'."
