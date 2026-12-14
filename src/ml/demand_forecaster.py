"""AI-based Spare Parts Demand Forecasting with time-based validation and XAI."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.inspection import permutation_importance
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from statsmodels.tsa.holtwinters import ExponentialSmoothing

from src.config import CRITICALITY_WEIGHTS
from src.data.preprocessing import DEMAND_FEATURE_COLS, build_demand_features

FEATURE_LABELS: Dict[str, str] = {
    "lag_1": "Prior Month Consumption (Lag-1)",
    "lag_2": "Two Months Ago Consumption (Lag-2)",
    "lag_3": "Three Months Ago Consumption (Lag-3)",
    "rolling_mean_3": "3-Month Rolling Demand Avg",
    "rolling_mean_6": "6-Month Rolling Demand Avg",
    "rolling_std_3": "Recent Demand Volatility (3M Std)",
    "operating_hours_lag1": "Prior Month Operating Hours",
    "breakdown_lag1": "Recent Breakdown Frequency",
    "pm_count": "Scheduled Preventive PM Count",
    "plant_utilization_pct": "Production Schedule Utilization %",
    "seasonal_index": "Seasonal Production Multiplier",
    "month_sin": "Annual Seasonality (Sin)",
    "month_cos": "Annual Seasonality (Cos)",
    "criticality_score": "Associated Machine Criticality",
    "time_idx": "Long-Term Consumption Trend",
}


@dataclass
class DemandForecastBundle:
    model_comparison: pd.DataFrame
    best_model_name: str
    best_metrics: Dict[str, float]
    validation_predictions: pd.DataFrame
    next_month_forecasts: pd.DataFrame
    future_trajectory: pd.DataFrame
    global_feature_importance: pd.DataFrame
    part_explanations: Dict[str, Dict[str, Any]]


def _eval_regression(y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, float]:
    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(np.sqrt(mean_squared_error(y_true, y_pred)))
    r2 = float(r2_score(y_true, y_pred)) if len(np.unique(y_true)) > 1 else 0.0
    return {"MAE": round(mae, 3), "RMSE": round(rmse, 3), "R2": round(r2, 3)}


def _holt_winters_forecast(series: np.ndarray, steps: int) -> np.ndarray:
    """Fit damped Holt-Winters / ExponentialSmoothing on a single part history."""
    s = np.asarray(series, dtype=float)
    if len(s) >= 24:
        try:
            model = ExponentialSmoothing(
                s,
                trend="add",
                damped_trend=True,
                seasonal="add",
                seasonal_periods=12,
                initialization_method="estimated",
            ).fit(optimized=True)
            return np.maximum(0.0, model.forecast(steps))
        except Exception:
            pass
    if len(s) >= 6:
        try:
            model = ExponentialSmoothing(
                s, trend="add", damped_trend=True, initialization_method="estimated"
            ).fit(optimized=True)
            return np.maximum(0.0, model.forecast(steps))
        except Exception:
            pass
    return np.full(steps, max(0.0, float(np.mean(s[-3:]))))


def train_and_forecast_demand(
    historical_demand: pd.DataFrame,
    spare_parts: pd.DataFrame,
    production_schedules: pd.DataFrame,
    val_months_count: int = 6,
    forecast_horizon_months: int = 6,
    demand_multiplier: float = 1.0,
) -> DemandForecastBundle:
    """Train & benchmark 4 forecasting models with strict time-based split."""
    feat_df = build_demand_features(historical_demand, production_schedules)
    unique_months = sorted(feat_df["month"].unique())
    if len(unique_months) <= val_months_count + 3:
        val_months_count = max(2, len(unique_months) // 4)

    val_months = set(unique_months[-val_months_count:])
    train_df = feat_df[~feat_df["month"].isin(val_months)].copy()
    val_df = feat_df[feat_df["month"].isin(val_months)].copy()

    X_train = train_df[DEMAND_FEATURE_COLS].values
    y_train = train_df["quantity_consumed"].values
    X_val = val_df[DEMAND_FEATURE_COLS].values
    y_val = val_df["quantity_consumed"].values

    candidates: Dict[str, Any] = {
        "Linear Regression (Ridge)": Pipeline([
            ("scaler", StandardScaler()),
            ("reg", Ridge(alpha=2.0, random_state=42)),
        ]),
        "Random Forest Regressor": RandomForestRegressor(
            n_estimators=180, max_depth=8, min_samples_leaf=3, random_state=42, n_jobs=1
        ),
        "Gradient Boosting Regressor": GradientBoostingRegressor(
            n_estimators=180, learning_rate=0.05, max_depth=3, subsample=0.85, random_state=42
        ),
    }

    comparison_rows: List[dict] = []
    val_preds_by_model: Dict[str, np.ndarray] = {}

    for name, model in candidates.items():
        model.fit(X_train, y_train)
        preds = np.maximum(0.0, model.predict(X_val))
        val_preds_by_model[name] = preds
        metrics = _eval_regression(y_val, preds)
        comparison_rows.append({"Model": name, **metrics})

    # 4th candidate: Per-Part Time-Series Holt-Winters
    hw_preds = np.zeros(len(val_df), dtype=float)
    raw_hist_sorted = historical_demand.sort_values(["part_id", "month"])
    val_cutoff_month = min(val_months)
    hw_series_cache: Dict[str, np.ndarray] = {}
    val_months_sorted = sorted(val_months)
    val_m_pos = {m: i for i, m in enumerate(val_months_sorted)}

    for part_id, grp in raw_hist_sorted.groupby("part_id"):
        tr_series = grp[grp["month"] < val_cutoff_month]["quantity_consumed"].values
        hw_series_cache[part_id] = _holt_winters_forecast(tr_series, len(val_months_sorted))

    for idx_row, (_, r) in enumerate(val_df.iterrows()):
        p_id = r["part_id"]
        pos = val_m_pos[r["month"]]
        hw_preds[idx_row] = hw_series_cache[p_id][pos]

    val_preds_by_model["Holt-Winters Time-Series"] = hw_preds
    comparison_rows.append({"Model": "Holt-Winters Time-Series", **_eval_regression(y_val, hw_preds)})

    comp_df = pd.DataFrame(comparison_rows).sort_values("RMSE", ascending=True).reset_index(drop=True)
    comp_df["Selected"] = False
    comp_df.loc[0, "Selected"] = True
    best_model_name = str(comp_df.loc[0, "Model"])
    best_metrics = {
        "MAE": float(comp_df.loc[0, "MAE"]),
        "RMSE": float(comp_df.loc[0, "RMSE"]),
        "R2": float(comp_df.loc[0, "R2"]),
    }

    # Store validation predictions for best model (and comparison chart)
    val_out = val_df[["month", "part_id", "part_name", "machine_id", "quantity_consumed"]].copy()
    val_out = val_out.rename(columns={"quantity_consumed": "actual_demand"})
    val_out["predicted_demand"] = np.round(val_preds_by_model[best_model_name], 2)

    # Fit global winning ML model (or best ML regressor for XAI if Holt-Winters wins) on full dataset
    best_ml_name = best_model_name if best_model_name != "Holt-Winters Time-Series" else str(
        comp_df[comp_df["Model"] != "Holt-Winters Time-Series"].iloc[0]["Model"]
    )
    final_ml_model = candidates[best_ml_name]
    final_ml_model.fit(feat_df[DEMAND_FEATURE_COLS].values, feat_df["quantity_consumed"].values)

    # Permutation importance on held-out validation model before full refit
    val_model_for_imp = candidates[best_ml_name]
    val_model_for_imp.fit(X_train, y_train)
    perm = permutation_importance(val_model_for_imp, X_val, y_val, n_repeats=10, random_state=42)
    imp_df = pd.DataFrame({
        "feature": DEMAND_FEATURE_COLS,
        "label": [FEATURE_LABELS[f] for f in DEMAND_FEATURE_COLS],
        "importance": np.maximum(0.0, perm.importances_mean),
    }).sort_values("importance", ascending=False).reset_index(drop=True)
    total_imp = imp_df["importance"].sum()
    imp_df["importance_pct"] = np.round(100.0 * imp_df["importance"] / (total_imp if total_imp > 0 else 1.0), 1)

    # Determine future months from production_schedules
    last_hist_month = feat_df["month"].max()
    future_sched = production_schedules[production_schedules["month"] > last_hist_month].sort_values("month")
    if len(future_sched) < forecast_horizon_months:
        # Extrapolate simple schedule rows if user uploaded shorter schedule
        last_dt = pd.to_datetime(last_hist_month + "-01")
        extra_rows = []
        base_util = float(production_schedules["plant_utilization_pct"].tail(3).mean()) if not production_schedules.empty else 82.0
        for step in range(1, forecast_horizon_months + 1):
            m_dt = last_dt + pd.DateOffset(months=step)
            m_str = m_dt.strftime("%Y-%m")
            if m_str not in set(future_sched["month"]):
                s_idx = round(1.0 + 0.18 * np.sin(2 * np.pi * (m_dt.month - 7) / 12.0), 3)
                extra_rows.append({
                    "month": m_str,
                    "plant_utilization_pct": round(base_util * s_idx, 1),
                    "seasonal_index": s_idx,
                    "scheduled_pm_events": 5,
                })
        if extra_rows:
            future_sched = pd.concat([future_sched, pd.DataFrame(extra_rows)], ignore_index=True).sort_values("month")
    future_sched = future_sched.head(forecast_horizon_months).reset_index(drop=True)

    # Fleet baseline feature vector (median) for local marginal XAI contributions
    baseline_vec = feat_df[DEMAND_FEATURE_COLS].median().values

    # Iterative multi-step forecast per spare part
    max_time_idx = float(feat_df["time_idx"].max())
    part_meta = spare_parts.set_index("part_id").to_dict("index")
    rmse_err = max(0.35, best_metrics["RMSE"])

    trajectory_rows: List[dict] = []
    next_month_rows: List[dict] = []
    part_explanations: Dict[str, Dict[str, Any]] = {}

    for part_id, p_hist in raw_hist_sorted.groupby("part_id"):
        if part_id not in part_meta:
            continue
        p_info = part_meta[part_id]
        hist_qtys = list(p_hist["quantity_consumed"].astype(float).values)
        last_row = p_hist.iloc[-1]
        crit = str(last_row["machine_criticality"])
        crit_score = CRITICALITY_WEIGHTS.get(crit, 0.5)
        op_hrs_last = float(last_row["operating_hours_month"])
        bd_last = float(last_row["breakdown_count"])

        # Precompute Holt-Winters trajectory if Holt-Winters won
        hw_future = _holt_winters_forecast(np.array(hist_qtys), forecast_horizon_months) if best_model_name == "Holt-Winters Time-Series" else None

        rolling_hist = hist_qtys.copy()
        part_next_features: np.ndarray | None = None

        for step_idx, sched_row in future_sched.iterrows():
            f_month = str(sched_row["month"])
            f_dt = pd.to_datetime(f_month + "-01")
            m_num = f_dt.month
            util_pct = float(sched_row["plant_utilization_pct"]) * demand_multiplier
            seasonal_idx = float(sched_row["seasonal_index"])
            pm_scheduled = 1.0 if step_idx % 3 == 0 else 0.0

            x_vec = np.array([
                rolling_hist[-1],
                rolling_hist[-2] if len(rolling_hist) >= 2 else rolling_hist[-1],
                rolling_hist[-3] if len(rolling_hist) >= 3 else rolling_hist[-1],
                float(np.mean(rolling_hist[-3:])),
                float(np.mean(rolling_hist[-6:])),
                float(np.std(rolling_hist[-3:], ddof=1)) if len(rolling_hist) >= 3 else 0.0,
                op_hrs_last * (util_pct / max(1.0, float(last_row["plant_utilization_pct"]))),
                bd_last if step_idx == 0 else max(0.0, bd_last * 0.5),
                pm_scheduled,
                util_pct,
                seasonal_idx,
                float(np.sin(2.0 * np.pi * m_num / 12.0)),
                float(np.cos(2.0 * np.pi * m_num / 12.0)),
                crit_score,
                max_time_idx + step_idx + 1,
            ], dtype=float)

            if step_idx == 0:
                part_next_features = x_vec.copy()

            if best_model_name == "Holt-Winters Time-Series" and hw_future is not None:
                pred_val = float(hw_future[step_idx]) * demand_multiplier
            else:
                pred_val = max(0.0, float(final_ml_model.predict(x_vec.reshape(1, -1))[0]))

            lower_90 = max(0.0, pred_val - 1.64 * rmse_err)
            upper_90 = pred_val + 1.64 * rmse_err

            trajectory_rows.append({
                "part_id": part_id,
                "part_name": p_info["part_name"],
                "machine_id": p_info["machine_id"],
                "month": f_month,
                "step": step_idx + 1,
                "predicted_demand": round(pred_val, 2),
                "lower_90": round(lower_90, 2),
                "upper_90": round(upper_90, 2),
                "plant_utilization_pct": round(util_pct, 1),
            })
            rolling_hist.append(pred_val)

        # Next month summary & local XAI explanation
        next_row = [r for r in trajectory_rows if r["part_id"] == part_id and r["step"] == 1][0]
        next_qty = next_row["predicted_demand"]
        hist_3m_avg = float(np.mean(hist_qtys[-3:]))
        hist_6m_avg = float(np.mean(hist_qtys[-6:]))
        horizon_3m_total = sum(r["predicted_demand"] for r in trajectory_rows if r["part_id"] == part_id and r["step"] <= 3)

        # Local perturbation attribution vs fleet median baseline
        base_pred = float(final_ml_model.predict(baseline_vec.reshape(1, -1))[0])
        contribs = []
        if part_next_features is not None:
            for f_i, f_name in enumerate(DEMAND_FEATURE_COLS):
                perturbed = baseline_vec.copy()
                perturbed[f_i] = part_next_features[f_i]
                delta = float(final_ml_model.predict(perturbed.reshape(1, -1))[0]) - base_pred
                contribs.append({
                    "feature": f_name,
                    "label": FEATURE_LABELS[f_name],
                    "value": round(float(part_next_features[f_i]), 2),
                    "baseline": round(float(baseline_vec[f_i]), 2),
                    "impact_units": round(delta, 2),
                })
        contrib_df = pd.DataFrame(contribs).reindex(
            pd.Series([abs(c["impact_units"]) for c in contribs]).sort_values(ascending=False).index
        ).reset_index(drop=True)

        top3 = contrib_df.head(3).to_dict("records")
        trend_pct = ((next_qty - hist_3m_avg) / max(0.5, hist_3m_avg)) * 100.0
        driver_phrases = [
            f"{d['label']} ({d['value']} vs fleet avg {d['baseline']}, {'+' if d['impact_units'] >= 0 else ''}{d['impact_units']} units)"
            for d in top3
        ]

        avail_qty = int(p_info["available_quantity"])
        min_stock = int(p_info["min_stock_level"])
        shortfall = max(0.0, next_qty - avail_qty)

        part_explanations[part_id] = {
            "part_id": part_id,
            "part_name": p_info["part_name"],
            "machine_id": p_info["machine_id"],
            "next_month": next_row["month"],
            "predicted_qty": next_qty,
            "lower_90": next_row["lower_90"],
            "upper_90": next_row["upper_90"],
            "hist_3m_avg": round(hist_3m_avg, 2),
            "trend_vs_3m_pct": round(trend_pct, 1),
            "contributions": contrib_df,
            "what_predicted": f"Predicted next-month demand ({next_row['month']}) for {p_info['part_name']} is {next_qty:.1f} units (90% CI: {next_row['lower_90']:.1f}–{next_row['upper_90']:.1f}).",
            "why_predicted": f"Forecast is {'+' if trend_pct >= 0 else ''}{trend_pct:.1f}% vs trailing 3-month average ({hist_3m_avg:.1f} units), driven by {best_model_name} learning historical consumption momentum, utilization schedule, and machine wear.",
            "influencing_data": driver_phrases,
            "recommended_action": (
                f"Initiate purchase order immediately: current stock ({avail_qty}) is below predicted 30-day demand ({next_qty:.1f}) and min stock ({min_stock})."
                if avail_qty < max(next_qty, min_stock)
                else f"Stock ({avail_qty}) covers next-month demand ({next_qty:.1f}); monitor against {p_info['vendor_lead_time_days']}-day vendor lead time."
            ),
            "consequence_if_ignored": (
                f"Projected shortfall of {shortfall:.1f} units threatens emergency expedite surcharges (+40%) and unplanned stoppage on {p_info['machine_id']}."
                if shortfall > 0
                else f"Ignoring demand trend may erode safety buffer below {min_stock} units ahead of upcoming production peaks."
            ),
        }

        next_month_rows.append({
            "part_id": part_id,
            "part_name": p_info["part_name"],
            "category": p_info["category"],
            "machine_id": p_info["machine_id"],
            "available_quantity": avail_qty,
            "min_stock_level": min_stock,
            "hist_3m_avg": round(hist_3m_avg, 2),
            "hist_6m_avg": round(hist_6m_avg, 2),
            "next_month": next_row["month"],
            "predicted_next_month": next_qty,
            "lower_90": next_row["lower_90"],
            "upper_90": next_row["upper_90"],
            "predicted_3m_total": round(horizon_3m_total, 2),
            "trend_pct": round(trend_pct, 1),
            "top_driver": top3[0]["label"] if top3 else "Historical Trend",
        })

    return DemandForecastBundle(
        model_comparison=comp_df,
        best_model_name=best_model_name,
        best_metrics=best_metrics,
        validation_predictions=val_out,
        next_month_forecasts=pd.DataFrame(next_month_rows).sort_values("predicted_next_month", ascending=False).reset_index(drop=True),
        future_trajectory=pd.DataFrame(trajectory_rows),
        global_feature_importance=imp_df,
        part_explanations=part_explanations,
    )
