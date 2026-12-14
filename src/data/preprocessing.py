"""Leakage-free feature engineering and preprocessing for ML models."""

from __future__ import annotations

from typing import Dict, List, Tuple

import numpy as np
import pandas as pd

from src.config import CRITICALITY_WEIGHTS, MACHINE_BASELINES

DEMAND_FEATURE_COLS: List[str] = [
    "lag_1",
    "lag_2",
    "lag_3",
    "rolling_mean_3",
    "rolling_mean_6",
    "rolling_std_3",
    "operating_hours_lag1",
    "breakdown_lag1",
    "pm_count",
    "plant_utilization_pct",
    "seasonal_index",
    "month_sin",
    "month_cos",
    "criticality_score",
    "time_idx",
]

PM_FEATURE_COLS: List[str] = [
    "temp_deviation",
    "vib_deviation",
    "pressure_deviation",
    "temp_ratio",
    "vib_ratio",
    "temp_roll7_mean",
    "vib_roll7_mean",
    "temp_slope_7d",
    "vib_slope_7d",
    "operating_hours_cum",
    "days_since_last_pm",
    "cumulative_failures",
    "criticality_score",
]


def build_demand_features(
    historical_demand: pd.DataFrame,
    production_schedules: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Build strictly causal lag/rolling features per part for demand forecasting.

    All lag and rolling statistics for month t are computed exclusively from
    months <= t - 1 so there is zero future data leakage during validation.
    """
    df = historical_demand.copy()
    df["month_dt"] = pd.to_datetime(df["month"] + "-01")
    df = df.sort_values(["part_id", "month_dt"]).reset_index(drop=True)

    # Global monotonic time index across months
    unique_months = sorted(df["month_dt"].unique())
    month_to_idx = {m: i for i, m in enumerate(unique_months)}
    df["time_idx"] = df["month_dt"].map(month_to_idx).astype(float)

    df["month_num"] = df["month_dt"].dt.month
    df["month_sin"] = np.sin(2.0 * np.pi * df["month_num"] / 12.0)
    df["month_cos"] = np.cos(2.0 * np.pi * df["month_num"] / 12.0)
    df["criticality_score"] = df["machine_criticality"].map(CRITICALITY_WEIGHTS).fillna(0.5)

    # Merge scheduled PM / utilization if provided (fallback to existing cols)
    if production_schedules is not None and not production_schedules.empty:
        sched_map = production_schedules.set_index("month")["plant_utilization_pct"].to_dict()
        df["plant_utilization_pct"] = df["month"].map(sched_map).fillna(df["plant_utilization_pct"])

    grouped = df.groupby("part_id", group_keys=False)
    df["lag_1"] = grouped["quantity_consumed"].shift(1)
    df["lag_2"] = grouped["quantity_consumed"].shift(2)
    df["lag_3"] = grouped["quantity_consumed"].shift(3)

    # Shifted by 1 before rolling so target month t is never inside window
    shifted_qty = grouped["quantity_consumed"].shift(1)
    df["rolling_mean_3"] = shifted_qty.groupby(df["part_id"]).transform(lambda s: s.rolling(3, min_periods=1).mean())
    df["rolling_mean_6"] = shifted_qty.groupby(df["part_id"]).transform(lambda s: s.rolling(6, min_periods=1).mean())
    df["rolling_std_3"] = shifted_qty.groupby(df["part_id"]).transform(lambda s: s.rolling(3, min_periods=2).std()).fillna(0.0)

    df["operating_hours_lag1"] = grouped["operating_hours_month"].shift(1)
    df["breakdown_lag1"] = grouped["breakdown_count"].shift(1)

    # Drop first 3 months per part where lag_1..lag_3 are incomplete
    feature_df = df.dropna(subset=["lag_1", "lag_2", "lag_3", "operating_hours_lag1", "breakdown_lag1"]).copy()
    return feature_df


def build_pm_features(
    sensor_readings: pd.DataFrame,
    machines: pd.DataFrame,
) -> pd.DataFrame:
    """Build causal rolling & deviation telemetry features per machine for PM classification."""
    df = sensor_readings.copy()
    df["reading_dt"] = pd.to_datetime(df["reading_date"])
    df = df.sort_values(["machine_id", "reading_dt"]).reset_index(drop=True)

    crit_map = machines.set_index("machine_id")["criticality"].to_dict()
    df["criticality"] = df["machine_id"].map(crit_map).fillna("Medium")
    df["criticality_score"] = df["criticality"].map(CRITICALITY_WEIGHTS).fillna(0.5)

    # Vectorized baseline lookup
    nom_t = df["machine_type"].map(lambda t: MACHINE_BASELINES.get(t, {}).get("temp_c", 60.0))
    nom_v = df["machine_type"].map(lambda t: MACHINE_BASELINES.get(t, {}).get("vib_mms", 2.8))
    nom_p = df["machine_type"].map(lambda t: MACHINE_BASELINES.get(t, {}).get("pressure_bar", 10.0))
    max_t = df["machine_type"].map(lambda t: MACHINE_BASELINES.get(t, {}).get("temp_max", 85.0))
    max_v = df["machine_type"].map(lambda t: MACHINE_BASELINES.get(t, {}).get("vib_max", 6.5))
    dev_p = df["machine_type"].map(lambda t: MACHINE_BASELINES.get(t, {}).get("press_dev", 2.5))

    df["temp_deviation"] = df["temperature_c"] - nom_t
    df["vib_deviation"] = df["vibration_mms"] - nom_v
    df["pressure_deviation"] = (df["pressure_bar"] - nom_p).abs() / dev_p.replace(0, 1.0)
    df["temp_ratio"] = (df["temperature_c"] - nom_t) / (max_t - nom_t).replace(0, 1.0)
    df["vib_ratio"] = (df["vibration_mms"] - nom_v) / (max_v - nom_v).replace(0, 1.0)

    # Causal 7-day rolling statistics and 7-day trend slope per machine
    g = df.groupby("machine_id", group_keys=False)
    df["temp_roll7_mean"] = g["temp_deviation"].transform(lambda s: s.rolling(7, min_periods=1).mean())
    df["vib_roll7_mean"] = g["vib_deviation"].transform(lambda s: s.rolling(7, min_periods=1).mean())
    df["temp_slope_7d"] = (g["temperature_c"].transform(lambda s: s - s.shift(6).bfill()) / 6.0).fillna(0.0)
    df["vib_slope_7d"] = (g["vibration_mms"].transform(lambda s: s - s.shift(6).bfill()) / 6.0).fillna(0.0)
    for col in PM_FEATURE_COLS:
        df[col] = df[col].fillna(0.0)

    return df
