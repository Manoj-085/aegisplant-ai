"""Predictive Maintenance ML module with time-based evaluation, calibration, and XAI."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List

import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from src.config import CRITICALITY_WEIGHTS, MACHINE_BASELINES
from src.data.preprocessing import PM_FEATURE_COLS, build_pm_features

PM_FEATURE_LABELS: Dict[str, str] = {
    "temp_deviation": "Temperature Above Nominal (°C)",
    "vib_deviation": "Vibration Above Nominal (mm/s)",
    "pressure_deviation": "Normalized Pressure Deviation",
    "temp_ratio": "Thermal Limit Utilization Ratio",
    "vib_ratio": "Vibration Limit Utilization Ratio",
    "temp_roll7_mean": "7-Day Avg Temperature Deviation",
    "vib_roll7_mean": "7-Day Avg Vibration Deviation",
    "temp_slope_7d": "7-Day Temperature Rise Rate",
    "vib_slope_7d": "7-Day Vibration Rise Rate",
    "operating_hours_cum": "Cumulative Operating Hours",
    "days_since_last_pm": "Days Since Last Maintenance",
    "cumulative_failures": "Historical Failure Count",
    "criticality_score": "Asset Criticality Weight",
}


@dataclass
class PredictiveMaintenanceBundle:
    model_comparison: pd.DataFrame
    best_model_name: str
    best_metrics: Dict[str, Any]
    confusion_matrix_arr: np.ndarray
    machine_predictions: pd.DataFrame
    global_feature_importance: pd.DataFrame
    machine_explanations: Dict[str, Dict[str, Any]]


def risk_tier_from_prob(prob: float) -> str:
    if prob >= 0.70:
        return "Critical"
    if prob >= 0.45:
        return "High"
    if prob >= 0.22:
        return "Medium"
    return "Low"


def _build_candidates(use_calibration: bool = True) -> Dict[str, Any]:
    rf = RandomForestClassifier(
        n_estimators=180, max_depth=8, min_samples_leaf=4, class_weight="balanced", random_state=42, n_jobs=1
    )
    gb = GradientBoostingClassifier(
        n_estimators=140, learning_rate=0.05, max_depth=3, subsample=0.85, random_state=42
    )
    lr = Pipeline([
        ("scaler", StandardScaler()),
        ("clf", LogisticRegression(max_iter=1000, class_weight="balanced", C=1.0, random_state=42)),
    ])
    if use_calibration:
        return {
            "Logistic Regression (Calibrated)": CalibratedClassifierCV(lr, method="sigmoid", cv=3),
            "Random Forest (Calibrated)": CalibratedClassifierCV(rf, method="sigmoid", cv=3),
            "Gradient Boosting (Calibrated)": CalibratedClassifierCV(gb, method="sigmoid", cv=3),
        }
    return {
        "Logistic Regression": lr,
        "Random Forest Classifier": rf,
        "Gradient Boosting Classifier": gb,
    }


def _score_live_machine_features(
    machines: pd.DataFrame,
    pm_feat_df: pd.DataFrame,
    forced_failed_machines: set[str] | None = None,
) -> pd.DataFrame:
    """Construct live feature vector per registered machine using latest telemetry + current machine state."""
    forced = forced_failed_machines or set()
    latest_telemetry = (
        pm_feat_df.sort_values("reading_dt")
        .groupby("machine_id")
        .last()
        .reset_index()
    )
    tel_map = latest_telemetry.set_index("machine_id").to_dict("index")
    ref_date = pd.to_datetime(pm_feat_df["reading_date"]).max() if not pm_feat_df.empty else pd.Timestamp(datetime.now().date())

    rows: List[dict] = []
    for _, m in machines.iterrows():
        m_id = str(m["machine_id"])
        m_type = str(m["machine_type"])
        base = MACHINE_BASELINES.get(m_type, {"temp_c": 60.0, "vib_mms": 2.8, "pressure_bar": 10.0, "temp_max": 85.0, "vib_max": 6.5, "press_dev": 2.5})

        temp_c = float(m["temperature_c"])
        vib_mms = float(m["vibration_mms"])
        pressure_bar = float(m["pressure_bar"])
        op_hrs = float(m["operating_hours"])
        prev_fails = int(m["previous_failures"])
        crit = str(m["criticality"])

        if m_id in forced:
            temp_c = max(temp_c, base["temp_max"] + 6.0)
            vib_mms = max(vib_mms, base["vib_max"] + 2.2)

        temp_dev = temp_c - base["temp_c"]
        vib_dev = vib_mms - base["vib_mms"]
        press_dev = abs(pressure_bar - base["pressure_bar"]) / max(0.1, base["press_dev"])
        temp_ratio = temp_dev / max(1.0, base["temp_max"] - base["temp_c"])
        vib_ratio = vib_dev / max(0.5, base["vib_max"] - base["vib_mms"])

        try:
            last_pm_dt = pd.to_datetime(m["last_maintenance_date"])
            days_since_pm = max(0, int((ref_date - last_pm_dt).days))
        except Exception:
            days_since_pm = 45

        tel = tel_map.get(m_id, {})
        temp_roll7 = float(tel.get("temp_roll7_mean", temp_dev))
        vib_roll7 = float(tel.get("vib_roll7_mean", vib_dev))
        temp_slope = float(tel.get("temp_slope_7d", 0.0))
        vib_slope = float(tel.get("vib_slope_7d", 0.0))

        # If live machine values were updated above historical snapshot, blend rolling stats upward
        if abs(temp_dev - tel.get("temp_deviation", temp_dev)) > 1.5:
            temp_roll7 = 0.5 * temp_roll7 + 0.5 * temp_dev
            temp_slope = max(temp_slope, 0.35 if temp_dev > 5 else 0.0)
        if abs(vib_dev - tel.get("vib_deviation", vib_dev)) > 0.4:
            vib_roll7 = 0.5 * vib_roll7 + 0.5 * vib_dev
            vib_slope = max(vib_slope, 0.15 if vib_dev > 1.0 else 0.0)

        rows.append({
            "machine_id": m_id,
            "machine_name": m["machine_name"],
            "machine_type": m_type,
            "production_line": m["production_line"],
            "criticality": crit,
            "downtime_cost_per_hr": float(m["downtime_cost_per_hr"]),
            "operating_hours": op_hrs,
            "temperature_c": round(temp_c, 2),
            "vibration_mms": round(vib_mms, 2),
            "pressure_bar": round(pressure_bar, 2),
            "last_maintenance_date": m["last_maintenance_date"],
            "previous_failures": prev_fails,
            "est_repair_hours": float(m.get("est_repair_hours", 4.0)),
            "temp_deviation": temp_dev,
            "vib_deviation": vib_dev,
            "pressure_deviation": press_dev,
            "temp_ratio": temp_ratio,
            "vib_ratio": vib_ratio,
            "temp_roll7_mean": temp_roll7,
            "vib_roll7_mean": vib_roll7,
            "temp_slope_7d": temp_slope,
            "vib_slope_7d": vib_slope,
            "operating_hours_cum": op_hrs,
            "days_since_last_pm": days_since_pm,
            "cumulative_failures": prev_fails,
            "criticality_score": CRITICALITY_WEIGHTS.get(crit, 0.5),
            "forced_failure": m_id in forced,
        })
    return pd.DataFrame(rows)


def train_and_predict_maintenance(
    sensor_readings: pd.DataFrame,
    machines: pd.DataFrame,
    forced_failed_machines: set[str] | None = None,
) -> PredictiveMaintenanceBundle:
    """Train calibrated classifiers on time-split sensor history and score all machines."""
    feat_df = build_pm_features(sensor_readings, machines)
    unique_dates = sorted(feat_df["reading_dt"].unique())
    split_idx = max(10, int(len(unique_dates) * 0.72))
    split_date = unique_dates[min(split_idx, len(unique_dates) - 2)]

    train_df = feat_df[feat_df["reading_dt"] <= split_date].copy()
    test_df = feat_df[feat_df["reading_dt"] > split_date].copy()

    # Fallback if test slice happens to lack positive labels (e.g. minimal custom CSV)
    if train_df["failure_within_14d"].nunique() < 2 or test_df["failure_within_14d"].nunique() < 2:
        pos_df = feat_df[feat_df["failure_within_14d"] == 1]
        neg_df = feat_df[feat_df["failure_within_14d"] == 0]
        tr_pos = pos_df.iloc[: max(1, int(len(pos_df) * 0.7))]
        te_pos = pos_df.iloc[max(1, int(len(pos_df) * 0.7)) :]
        tr_neg = neg_df.iloc[: max(1, int(len(neg_df) * 0.7))]
        te_neg = neg_df.iloc[max(1, int(len(neg_df) * 0.7)) :]
        train_df = pd.concat([tr_pos, tr_neg], ignore_index=True)
        test_df = pd.concat([te_pos, te_neg], ignore_index=True)

    X_train = train_df[PM_FEATURE_COLS].values
    y_train = train_df["failure_within_14d"].astype(int).values
    X_test = test_df[PM_FEATURE_COLS].values
    y_test = test_df["failure_within_14d"].astype(int).values

    pos_count = int(y_train.sum())
    can_calibrate = pos_count >= 12 and (len(y_train) - pos_count) >= 12
    candidates = _build_candidates(use_calibration=can_calibrate)

    comparison_rows: List[dict] = []
    cm_by_model: Dict[str, np.ndarray] = {}
    fitted_val_models: Dict[str, Any] = {}

    for name, clf in candidates.items():
        clf.fit(X_train, y_train)
        fitted_val_models[name] = clf
        probs = clf.predict_proba(X_test)[:, 1]
        preds = (probs >= 0.45).astype(int)

        acc = float(accuracy_score(y_test, preds))
        prec = float(precision_score(y_test, preds, zero_division=0))
        rec = float(recall_score(y_test, preds, zero_division=0))
        f1 = float(f1_score(y_test, preds, zero_division=0))
        roc = float(roc_auc_score(y_test, probs)) if len(np.unique(y_test)) > 1 else 0.5
        cm = confusion_matrix(y_test, preds, labels=[0, 1])

        cm_by_model[name] = cm
        comparison_rows.append({
            "Model": name,
            "Accuracy": round(acc, 3),
            "Precision": round(prec, 3),
            "Recall": round(rec, 3),
            "F1_Score": round(f1, 3),
            "ROC_AUC": round(roc, 3),
        })

    comp_df = pd.DataFrame(comparison_rows).sort_values(["F1_Score", "ROC_AUC"], ascending=False).reset_index(drop=True)
    comp_df["Selected"] = False
    comp_df.loc[0, "Selected"] = True
    best_model_name = str(comp_df.loc[0, "Model"])
    best_metrics = comp_df.loc[0].to_dict()
    best_cm = cm_by_model[best_model_name]

    # Permutation importance on held-out test split
    perm = permutation_importance(fitted_val_models[best_model_name], X_test, y_test, n_repeats=8, random_state=42)
    imp_df = pd.DataFrame({
        "feature": PM_FEATURE_COLS,
        "label": [PM_FEATURE_LABELS[f] for f in PM_FEATURE_COLS],
        "importance": np.maximum(0.0, perm.importances_mean),
    }).sort_values("importance", ascending=False).reset_index(drop=True)
    tot = imp_df["importance"].sum()
    imp_df["importance_pct"] = np.round(100.0 * imp_df["importance"] / (tot if tot > 0 else 1.0), 1)

    # Refit winning classifier architecture on full historical sensor dataset for live scoring
    full_can_cal = int(feat_df["failure_within_14d"].sum()) >= 12
    final_candidates = _build_candidates(use_calibration=full_can_cal)
    # Match exact key if calibration setting matches, else fallback to first
    final_model = final_candidates.get(best_model_name, list(final_candidates.values())[0])
    final_model.fit(feat_df[PM_FEATURE_COLS].values, feat_df["failure_within_14d"].astype(int).values)

    # Healthy fleet baseline (median of non-failing telemetry) for local risk attribution
    healthy_df = feat_df[feat_df["failure_within_14d"] == 0]
    healthy_baseline = (healthy_df[PM_FEATURE_COLS] if not healthy_df.empty else feat_df[PM_FEATURE_COLS]).median().values
    base_risk_prob = float(final_model.predict_proba(healthy_baseline.reshape(1, -1))[0, 1])

    live_df = _score_live_machine_features(machines, feat_df, forced_failed_machines=forced_failed_machines)
    X_live = live_df[PM_FEATURE_COLS].values
    live_probs = final_model.predict_proba(X_live)[:, 1]

    # If a machine was explicitly injected as failed in What-If simulation, ensure critical failure probability
    for i, is_forced in enumerate(live_df["forced_failure"].values):
        if is_forced:
            live_probs[i] = max(float(live_probs[i]), 0.92)

    live_df["failure_probability"] = np.round(live_probs, 4)
    live_df["failure_prob_pct"] = np.round(live_probs * 100.0, 1)
    live_df["risk_level"] = [risk_tier_from_prob(p) for p in live_probs]

    # Compute local XAI explanations for each machine
    explanations: Dict[str, Dict[str, Any]] = {}
    top_driver_col: List[str] = []

    for idx_m, row in live_df.iterrows():
        m_id = str(row["machine_id"])
        x_m = X_live[idx_m]
        prob = float(row["failure_probability"])
        tier = str(row["risk_level"])

        contribs = []
        for f_i, f_name in enumerate(PM_FEATURE_COLS):
            perturbed = healthy_baseline.copy()
            perturbed[f_i] = x_m[f_i]
            delta_prob = float(final_model.predict_proba(perturbed.reshape(1, -1))[0, 1]) - base_risk_prob
            contribs.append({
                "feature": f_name,
                "label": PM_FEATURE_LABELS[f_name],
                "value": round(float(x_m[f_i]), 2),
                "healthy_baseline": round(float(healthy_baseline[f_i]), 2),
                "risk_impact_pct": round(delta_prob * 100.0, 1),
            })

        c_df = pd.DataFrame(contribs).reindex(
            pd.Series([abs(c["risk_impact_pct"]) for c in contribs]).sort_values(ascending=False).index
        ).reset_index(drop=True)
        pos_drivers = c_df[c_df["risk_impact_pct"] > 0.2].head(3)
        if pos_drivers.empty:
            pos_drivers = c_df.head(2)

        top_driver = str(pos_drivers.iloc[0]["label"])
        top_driver_col.append(top_driver)

        driver_bullets = [
            f"{d['label']}: {d['value']} (healthy median: {d['healthy_baseline']}) -> {'+' if d['risk_impact_pct'] >= 0 else ''}{d['risk_impact_pct']}% risk shift"
            for d in pos_drivers.to_dict("records")
        ]

        dt_cost_8h = float(row["downtime_cost_per_hr"]) * float(row["est_repair_hours"])
        explanations[m_id] = {
            "machine_id": m_id,
            "machine_name": row["machine_name"],
            "risk_level": tier,
            "failure_probability_pct": float(row["failure_prob_pct"]),
            "contributions": c_df,
            "what_predicted": f"{m_id} ({row['machine_name']}) is assessed at {tier.upper()} risk with a calibrated 14-day failure probability of {row['failure_prob_pct']:.1f}%.",
            "why_predicted": f"Calibrated {best_model_name} detected sensor drift and wear accumulation exceeding healthy fleet baselines (baseline risk {base_risk_prob*100:.1f}%).",
            "influencing_data": driver_bullets,
            "recommended_action": (
                f"Dispatch maintenance team immediately for targeted inspection/overhaul (~{row['est_repair_hours']:.1f} hrs) and verify critical spare parts readiness."
                if tier in ("Critical", "High")
                else f"Schedule preventive inspection during upcoming planned downtime ({int(row['days_since_last_pm'])} days since last PM)."
            ),
            "consequence_if_ignored": f"Unplanned breakdown on {row['production_line']} risks ~${dt_cost_8h:,.0f} in lost production ({row['est_repair_hours']:.1f}h @ ${row['downtime_cost_per_hr']:,.0f}/hr) plus secondary component damage.",
        }

    live_df["primary_risk_driver"] = top_driver_col
    live_df = live_df.sort_values("failure_probability", ascending=False).reset_index(drop=True)

    return PredictiveMaintenanceBundle(
        model_comparison=comp_df,
        best_model_name=best_model_name,
        best_metrics=best_metrics,
        confusion_matrix_arr=best_cm,
        machine_predictions=live_df,
        global_feature_importance=imp_df,
        machine_explanations=explanations,
    )
