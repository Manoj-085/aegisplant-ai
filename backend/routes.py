"""FastAPI REST API routes exposing all AegisPlant AI modules."""

from __future__ import annotations

import io
from typing import Any, Dict

import pandas as pd
from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import PlainTextResponse, Response

from backend.schemas import (
    AssistantQueryRequest,
    MachineUpsertRequest,
    ReorderDecisionRequest,
    SensorReadingRequest,
    SparePartUpsertRequest,
    StockAdjustRequest,
    WhatIfRequest,
)
from backend.service import PipelineService, df_to_records, serialize_explanation, to_python_scalar
from src.config import COST_ASSUMPTIONS, MACHINE_BASELINES
from src.data.database import REQUIRED_SCHEMAS
from src.engine.assistant import answer_planning_question
from src.engine.what_if import run_what_if_simulation
from src.reports.report_generator import generate_executive_markdown_report

router = APIRouter(prefix="/api", tags=["AegisPlant AI"])


def get_service(request: Request) -> PipelineService:
    return request.app.state.pipeline_service


# ------------------------------------------------------------------------------
# Health & Metadata
# ------------------------------------------------------------------------------
@router.get("/health")
def health_check(svc: PipelineService = Depends(get_service)) -> Dict[str, Any]:
    state = svc.get_state()
    return {
        "status": "ok",
        "data_version": state["data_version"],
        "is_synthetic": state["is_synthetic"],
        "table_counts": svc.db.get_table_counts(),
        "best_demand_model": state["demand"].best_model_name,
        "best_pm_model": state["pm"].best_model_name,
    }


# ------------------------------------------------------------------------------
# Module 1: Executive Dashboard
# ------------------------------------------------------------------------------
@router.get("/dashboard")
def get_dashboard(svc: PipelineService = Depends(get_service)) -> Dict[str, Any]:
    state = svc.get_state()
    data = state["data"]
    machines_df = data["machines"]
    parts_df = data["spare_parts"]
    wo_df = data["work_orders"]
    demand_df = data["historical_demand"]
    demand_bundle = state["demand"]
    pm_bundle = state["pm"]
    inv_bundle = state["inv"]
    priorities_df = state["priorities"]
    cost_sum = {k: to_python_scalar(v) for k, v in inv_bundle.cost_summary.items()}

    low_stock_cnt = int((parts_df["available_quantity"] < parts_df["min_stock_level"]).sum())
    crit_parts_cnt = int(inv_bundle.reorder_plan["emergency_warning"].sum())
    pred_next_month_total = round(float(demand_bundle.next_month_forecasts["predicted_next_month"].sum()), 1)
    high_risk_cnt = int(pm_bundle.machine_predictions["risk_level"].isin(["High", "Critical"]).sum())
    pending_wo_cnt = int(wo_df["status"].isin(["Open", "Scheduled"]).sum())
    action_parts_cnt = int((inv_bundle.reorder_plan["recommended_reorder_qty"] > 0).sum())
    top_risk_row = pm_bundle.machine_predictions.iloc[0]

    kpis = {
        "registered_machines": int(len(machines_df)),
        "critical_machines_count": int((machines_df["criticality"] == "Critical").sum()),
        "registered_spare_parts": int(len(parts_df)),
        "suppliers_count": int(parts_df["supplier_name"].nunique()),
        "current_inventory_value": cost_sum["current_inventory_value"],
        "current_annual_carrying_cost": cost_sum["current_annual_carrying_cost"],
        "critical_shortage_alerts": crit_parts_cnt,
        "low_stock_count": low_stock_cnt,
        "predicted_next_month_demand": pred_next_month_total,
        "demand_best_rmse": to_python_scalar(demand_bundle.best_metrics["RMSE"]),
        "high_critical_risk_machines": high_risk_cnt,
        "top_risk_machine_id": str(top_risk_row["machine_id"]),
        "top_risk_prob_pct": to_python_scalar(top_risk_row["failure_prob_pct"]),
        "pending_work_orders": pending_wo_cnt,
        "recommended_po_spend": cost_sum["recommended_po_spend"],
        "actionable_po_count": action_parts_cnt,
        "total_projected_annual_benefit": cost_sum["total_projected_annual_benefit"],
    }

    top_inv = inv_bundle.reorder_plan.sort_values("predicted_monthly_demand", ascending=False).head(10)
    hist_agg = (
        demand_df.groupby("month", as_index=False)["quantity_consumed"]
        .sum()
        .rename(columns={"quantity_consumed": "actual_units"})
    )
    fut_agg = demand_bundle.future_trajectory.groupby("month", as_index=False)[
        ["predicted_demand", "lower_90", "upper_90"]
    ].sum()

    plant_trend: list[dict[str, Any]] = []
    for r in df_to_records(hist_agg):
        plant_trend.append({
            "month": r["month"],
            "actual_units": r["actual_units"],
            "predicted_demand": None,
            "lower_90": None,
            "upper_90": None,
        })
    for r in df_to_records(fut_agg):
        plant_trend.append({
            "month": r["month"],
            "actual_units": None,
            "predicted_demand": round(r["predicted_demand"], 2),
            "lower_90": round(r["lower_90"], 2),
            "upper_90": round(r["upper_90"], 2),
        })

    urgent_tbl = inv_bundle.reorder_plan[inv_bundle.reorder_plan["recommended_reorder_qty"] > 0][
        [
            "part_id", "part_name", "machine_id", "available_quantity",
            "reorder_point", "recommended_reorder_qty", "suggested_reorder_date", "stock_status",
        ]
    ].head(8)

    return {
        "is_synthetic": state["is_synthetic"],
        "best_demand_model": demand_bundle.best_model_name,
        "best_pm_model": pm_bundle.best_model_name,
        "kpis": kpis,
        "top_parts_comparison": df_to_records(
            top_inv[["part_id", "part_name", "available_quantity", "predicted_monthly_demand", "reorder_point"]]
        ),
        "asset_risk_matrix": df_to_records(
            priorities_df[[
                "machine_id", "machine_name", "priority_band", "priority_score",
                "failure_prob_pct", "downtime_cost_per_hr", "parts_readiness",
            ]]
        ),
        "plant_demand_trend": plant_trend,
        "top_priorities": df_to_records(priorities_df.head(6)),
        "urgent_procurement": df_to_records(urgent_tbl),
    }


# ------------------------------------------------------------------------------
# Module 2: Asset & Machine Health
# ------------------------------------------------------------------------------
@router.get("/machines")
def list_machines(svc: PipelineService = Depends(get_service)) -> Dict[str, Any]:
    state = svc.get_state()
    machines_df = state["data"]["machines"]
    pm_df = state["pm"].machine_predictions
    merged = machines_df.merge(
        pm_df[["machine_id", "failure_prob_pct", "risk_level", "primary_risk_driver"]],
        on="machine_id",
        how="left",
    )
    return {
        "machines": df_to_records(merged),
        "production_lines": sorted(machines_df["production_line"].unique().tolist()),
        "machine_types": list(MACHINE_BASELINES.keys()),
        "baselines": MACHINE_BASELINES,
    }


@router.get("/machines/{machine_id}/telemetry")
def get_machine_telemetry(machine_id: str, svc: PipelineService = Depends(get_service)) -> Dict[str, Any]:
    state = svc.get_state()
    machines_df = state["data"]["machines"]
    match = machines_df[machines_df["machine_id"] == machine_id.upper()]
    if match.empty:
        raise HTTPException(status_code=404, detail=f"Machine '{machine_id}' not found.")

    m_row = match.iloc[0]
    m_type = str(m_row["machine_type"])
    base = MACHINE_BASELINES.get(m_type, {"temp_max": 85.0, "vib_max": 6.5})
    sensor_df = state["data"]["sensor_readings"]
    wo_df = state["data"]["work_orders"]

    tel = sensor_df[sensor_df["machine_id"] == machine_id.upper()].sort_values("reading_date").tail(90).copy()
    tel["vibration_scaled"] = (tel["vibration_mms"] * 10.0).round(2)
    wos = wo_df[wo_df["machine_id"] == machine_id.upper()].sort_values("created_date", ascending=False).head(20)

    return {
        "machine_id": machine_id.upper(),
        "machine_name": str(m_row["machine_name"]),
        "machine_type": m_type,
        "temp_max_limit": base["temp_max"],
        "vib_max_limit": base["vib_max"],
        "telemetry": df_to_records(tel[["reading_date", "temperature_c", "vibration_mms", "vibration_scaled", "pressure_bar"]]),
        "work_orders": df_to_records(wos),
    }


@router.post("/machines")
def upsert_machine(payload: MachineUpsertRequest, svc: PipelineService = Depends(get_service)) -> Dict[str, Any]:
    if payload.machine_type not in MACHINE_BASELINES:
        raise HTTPException(status_code=400, detail=f"Unsupported machine_type '{payload.machine_type}'.")
    m_id = payload.machine_id.strip().upper()
    existing = svc.db.load_table("machines")
    prev = existing[existing["machine_id"] == m_id]
    b = MACHINE_BASELINES[payload.machine_type]

    svc.db.upsert_machine({
        "machine_id": m_id,
        "machine_name": payload.machine_name.strip(),
        "machine_type": payload.machine_type,
        "production_line": payload.production_line.strip(),
        "criticality": payload.criticality,
        "downtime_cost_per_hr": payload.downtime_cost_per_hr,
        "installation_date": str(prev.iloc[0]["installation_date"]) if not prev.empty else payload.installation_date,
        "operating_hours": payload.operating_hours,
        "temperature_c": float(prev.iloc[0]["temperature_c"]) if not prev.empty else b["temp_c"],
        "vibration_mms": float(prev.iloc[0]["vibration_mms"]) if not prev.empty else b["vib_mms"],
        "pressure_bar": float(prev.iloc[0]["pressure_bar"]) if not prev.empty else b["pressure_bar"],
        "last_maintenance_date": str(prev.iloc[0]["last_maintenance_date"]) if not prev.empty else "2026-11-20",
        "previous_failures": payload.previous_failures,
        "est_repair_hours": payload.est_repair_hours,
        "is_synthetic": 0,
    })
    svc.invalidate()
    return {"message": f"Saved machine {m_id} to SQLite and invalidated ML cache.", "machine_id": m_id}


@router.post("/machines/{machine_id}/sensors")
def log_sensor_reading(
    machine_id: str, payload: SensorReadingRequest, svc: PipelineService = Depends(get_service)
) -> Dict[str, Any]:
    m_id = machine_id.strip().upper()
    try:
        svc.db.append_sensor_reading(
            m_id,
            payload.temperature_c,
            payload.vibration_mms,
            payload.pressure_bar,
            payload.operating_hours,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    svc.invalidate()
    return {"message": f"Updated sensor telemetry for {m_id} and re-scored ML models.", "machine_id": m_id}


# ------------------------------------------------------------------------------
# Module 3: Smart Spare Parts Inventory
# ------------------------------------------------------------------------------
@router.get("/inventory")
def get_inventory(svc: PipelineService = Depends(get_service)) -> Dict[str, Any]:
    state = svc.get_state()
    plan_df = state["inv"].reorder_plan
    return {
        "parts": df_to_records(plan_df),
        "categories": sorted(plan_df["category"].unique().tolist()),
        "stock_statuses": sorted(plan_df["stock_status"].unique().tolist()),
        "machine_ids": sorted(state["data"]["machines"]["machine_id"].unique().tolist()),
    }


@router.post("/inventory/parts")
def upsert_spare_part(payload: SparePartUpsertRequest, svc: PipelineService = Depends(get_service)) -> Dict[str, Any]:
    p_id = payload.part_id.strip().upper()
    m_id = payload.machine_id.strip().upper()
    machines_df = svc.db.load_table("machines")
    if m_id not in set(machines_df["machine_id"]):
        raise HTTPException(status_code=400, detail=f"Unknown associated machine_id '{m_id}'.")

    svc.db.upsert_spare_part({
        "part_id": p_id,
        "part_name": payload.part_name.strip(),
        "category": payload.category.strip(),
        "machine_id": m_id,
        "available_quantity": payload.available_quantity,
        "min_stock_level": payload.min_stock_level,
        "historical_avg_monthly": max(1.0, float(payload.min_stock_level) * 0.8),
        "unit_price": payload.unit_price,
        "supplier_name": payload.supplier_name.strip(),
        "vendor_lead_time_days": payload.vendor_lead_time_days,
        "is_synthetic": 0,
    })
    svc.invalidate()
    return {"message": f"Saved spare part {p_id}.", "part_id": p_id}


@router.post("/inventory/parts/{part_id}/adjust")
def adjust_part_stock(
    part_id: str, payload: StockAdjustRequest, svc: PipelineService = Depends(get_service)
) -> Dict[str, Any]:
    p_id = part_id.strip().upper()
    delta = -int(payload.quantity) if payload.transaction_type == "consume" else int(payload.quantity)
    try:
        new_qty = svc.db.adjust_part_stock(p_id, delta, payload.reason.strip() or "Manual adjustment")
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    svc.invalidate()
    return {"message": f"Updated {p_id} inventory to {new_qty} units.", "part_id": p_id, "available_quantity": new_qty}


# ------------------------------------------------------------------------------
# Module 4: AI Demand Forecasting
# ------------------------------------------------------------------------------
@router.get("/forecasting")
def get_forecasting_overview(svc: PipelineService = Depends(get_service)) -> Dict[str, Any]:
    state = svc.get_state()
    d = state["demand"]
    return {
        "best_model_name": d.best_model_name,
        "best_metrics": {k: to_python_scalar(v) for k, v in d.best_metrics.items()},
        "model_comparison": df_to_records(d.model_comparison),
        "global_feature_importance": df_to_records(d.global_feature_importance.head(10)),
        "next_month_forecasts": df_to_records(d.next_month_forecasts),
    }


@router.get("/forecasting/{part_id}")
def get_part_forecast(part_id: str, svc: PipelineService = Depends(get_service)) -> Dict[str, Any]:
    p_id = part_id.strip().upper()
    state = svc.get_state()
    d = state["demand"]
    if p_id not in d.part_explanations:
        raise HTTPException(status_code=404, detail=f"Forecast not found for part '{p_id}'.")

    demand_df = state["data"]["historical_demand"]
    p_hist = demand_df[demand_df["part_id"] == p_id].sort_values("month")
    p_val = d.validation_predictions[d.validation_predictions["part_id"] == p_id].sort_values("month")
    p_fut = d.future_trajectory[d.future_trajectory["part_id"] == p_id].sort_values("month")

    val_map = p_val.set_index("month")["predicted_demand"].to_dict()
    series: list[dict[str, Any]] = []
    for _, r in p_hist.iterrows():
        m = str(r["month"])
        series.append({
            "month": m,
            "actual_demand": to_python_scalar(r["quantity_consumed"]),
            "validation_pred": to_python_scalar(val_map.get(m)),
            "future_forecast": None,
            "lower_90": None,
            "upper_90": None,
        })
    for _, r in p_fut.iterrows():
        series.append({
            "month": str(r["month"]),
            "actual_demand": None,
            "validation_pred": None,
            "future_forecast": to_python_scalar(r["predicted_demand"]),
            "lower_90": to_python_scalar(r["lower_90"]),
            "upper_90": to_python_scalar(r["upper_90"]),
        })

    return {
        "part_id": p_id,
        "trajectory": series,
        "explanation": serialize_explanation(d.part_explanations[p_id]),
    }


# ------------------------------------------------------------------------------
# Module 5: Predictive Maintenance
# ------------------------------------------------------------------------------
@router.get("/maintenance")
def get_predictive_maintenance(svc: PipelineService = Depends(get_service)) -> Dict[str, Any]:
    state = svc.get_state()
    pm = state["pm"]
    cm = pm.confusion_matrix_arr
    return {
        "best_model_name": pm.best_model_name,
        "best_metrics": {k: to_python_scalar(v) for k, v in pm.best_metrics.items()},
        "model_comparison": df_to_records(pm.model_comparison),
        "confusion_matrix": {
            "tn": int(cm[0, 0]),
            "fp": int(cm[0, 1]),
            "fn": int(cm[1, 0]),
            "tp": int(cm[1, 1]),
        },
        "global_feature_importance": df_to_records(pm.global_feature_importance.head(10)),
        "machine_predictions": df_to_records(pm.machine_predictions),
    }


@router.get("/maintenance/{machine_id}")
def get_machine_risk_explanation(machine_id: str, svc: PipelineService = Depends(get_service)) -> Dict[str, Any]:
    m_id = machine_id.strip().upper()
    state = svc.get_state()
    pm = state["pm"]
    if m_id not in pm.machine_explanations:
        raise HTTPException(status_code=404, detail=f"Machine '{m_id}' not found in risk predictions.")
    return {
        "machine_id": m_id,
        "explanation": serialize_explanation(pm.machine_explanations[m_id]),
    }


# ------------------------------------------------------------------------------
# Module 6: Maintenance Prioritization
# ------------------------------------------------------------------------------
@router.get("/priorities")
def get_priorities(
    weekly_tech_hours: float = Query(default=COST_ASSUMPTIONS["default_weekly_tech_hours"], ge=10.0, le=400.0),
    svc: PipelineService = Depends(get_service),
) -> Dict[str, Any]:
    state = svc.get_state(weekly_tech_hours=weekly_tech_hours)
    return {
        "weekly_tech_hours": float(weekly_tech_hours),
        "priorities": df_to_records(state["priorities"]),
    }


# ------------------------------------------------------------------------------
# Module 7: Reorder & Cost Optimizer
# ------------------------------------------------------------------------------
@router.get("/reorder-plan")
def get_reorder_plan(svc: PipelineService = Depends(get_service)) -> Dict[str, Any]:
    state = svc.get_state()
    inv = state["inv"]
    return {
        "cost_summary": {k: to_python_scalar(v) for k, v in inv.cost_summary.items()},
        "assumptions": {k: to_python_scalar(v) for k, v in inv.assumptions.items()},
        "reorder_plan": df_to_records(inv.reorder_plan),
        "risk_matrix": df_to_records(inv.risk_matrix),
    }


@router.post("/reorder-plan/{part_id}/decision")
def save_reorder_decision(
    part_id: str, payload: ReorderDecisionRequest, svc: PipelineService = Depends(get_service)
) -> Dict[str, Any]:
    p_id = part_id.strip().upper()
    state = svc.get_state()
    plan = state["inv"].reorder_plan
    match = plan[plan["part_id"] == p_id]
    if match.empty:
        raise HTTPException(status_code=404, detail=f"Spare part '{p_id}' not found.")

    rec_qty = int(match.iloc[0]["recommended_reorder_qty"])
    if payload.decision == "Accepted":
        final_qty = rec_qty
    elif payload.decision == "Rejected":
        final_qty = 0
    else:
        final_qty = int(payload.approved_qty if payload.approved_qty is not None else rec_qty)

    svc.db.save_reorder_decision(p_id, payload.decision, rec_qty, final_qty, payload.notes.strip())
    svc.invalidate()
    return {
        "message": f"Saved decision '{payload.decision}' ({final_qty} units) for {p_id}.",
        "part_id": p_id,
        "decision": payload.decision,
        "approved_qty": final_qty,
    }


# ------------------------------------------------------------------------------
# Module 8 & 4A: What-If Simulator & AI Assistant
# ------------------------------------------------------------------------------
@router.post("/what-if")
def run_what_if(payload: WhatIfRequest, svc: PipelineService = Depends(get_service)) -> Dict[str, Any]:
    state = svc.get_state(weekly_tech_hours=payload.weekly_tech_hours)
    sim_res = run_what_if_simulation(
        data=state["data"],
        baseline_priorities=state["priorities"],
        baseline_inventory=state["inv"],
        supplier_delay_days=payload.supplier_delay_days,
        demand_change_pct=payload.demand_change_pct,
        forced_failed_machines=[m.strip().upper() for m in payload.forced_failed_machines],
        inventory_shock_pct=payload.inventory_shock_pct,
        weekly_tech_hours=payload.weekly_tech_hours,
    )
    emergency_parts = sim_res.inventory_bundle.reorder_plan[sim_res.inventory_bundle.reorder_plan["emergency_warning"]]
    return {
        "delta_summary": {k: to_python_scalar(v) for k, v in sim_res.delta_summary.items()},
        "simulated_priorities": df_to_records(sim_res.priorities.head(12)),
        "simulated_emergency_parts": df_to_records(emergency_parts),
    }


@router.post("/assistant")
def ask_assistant(payload: AssistantQueryRequest, svc: PipelineService = Depends(get_service)) -> Dict[str, Any]:
    state = svc.get_state()
    answer = answer_planning_question(
        question=payload.question,
        priorities=state["priorities"],
        pm_bundle=state["pm"],
        demand_bundle=state["demand"],
        inv_bundle=state["inv"],
    )
    return {"question": payload.question, "answer": answer}


# ------------------------------------------------------------------------------
# Module 9: Data Upload, Reset & Reports
# ------------------------------------------------------------------------------
@router.get("/data/provenance")
def get_data_provenance(svc: PipelineService = Depends(get_service)) -> Dict[str, Any]:
    state = svc.get_state()
    return {
        "is_synthetic": state["is_synthetic"],
        "provenance": df_to_records(state["provenance"]),
        "schemas": REQUIRED_SCHEMAS,
    }


@router.post("/data/upload/{table_name}")
async def upload_csv(
    table_name: str,
    file: UploadFile = File(...),
    svc: PipelineService = Depends(get_service),
) -> Dict[str, Any]:
    if table_name not in REQUIRED_SCHEMAS:
        raise HTTPException(status_code=400, detail=f"Unsupported target table '{table_name}'.")
    raw_bytes = await file.read()
    try:
        up_df = pd.read_csv(io.BytesIO(raw_bytes))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to parse CSV: {exc}") from exc

    ok, msg = svc.db.ingest_uploaded_csv(table_name, up_df)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    svc.invalidate()
    return {"message": msg, "table_name": table_name, "rows_imported": len(up_df)}


@router.get("/data/template/{table_name}")
def download_csv_template(table_name: str, svc: PipelineService = Depends(get_service)) -> Response:
    if table_name not in REQUIRED_SCHEMAS:
        raise HTTPException(status_code=400, detail=f"Unsupported target table '{table_name}'.")
    df = svc.db.load_table(table_name).head(10).drop(columns=["is_synthetic", "id"], errors="ignore")
    csv_text = df.to_csv(index=False)
    return Response(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{table_name}_template.csv"'},
    )


@router.post("/data/reset-synthetic")
def reset_synthetic_data(svc: PipelineService = Depends(get_service)) -> Dict[str, Any]:
    counts = svc.db.seed_synthetic_data(force=True)
    svc.invalidate()
    return {"message": "Restored deterministic synthetic manufacturing datasets.", "counts": counts}


@router.get("/reports/executive")
def get_executive_report(
    download: bool = Query(default=False),
    svc: PipelineService = Depends(get_service),
) -> Any:
    state = svc.get_state()
    md = generate_executive_markdown_report(
        state["data"]["machines"],
        state["data"]["spare_parts"],
        state["priorities"],
        state["demand"],
        state["pm"],
        state["inv"],
        is_synthetic=state["is_synthetic"],
    )
    if download:
        return PlainTextResponse(
            content=md,
            media_type="text/markdown",
            headers={"Content-Disposition": 'attachment; filename="AegisPlant_Executive_Report.md"'},
        )
    return {"markdown": md, "is_synthetic": state["is_synthetic"]}


@router.get("/reports/export/{export_type}")
def export_csv_report(export_type: str, svc: PipelineService = Depends(get_service)) -> Response:
    state = svc.get_state()
    if export_type == "priorities":
        df = state["priorities"]
        filename = "maintenance_priority_queue.csv"
    elif export_type == "reorder_plan":
        df = state["inv"].reorder_plan
        filename = "spare_parts_reorder_plan.csv"
    elif export_type == "forecasts":
        df = state["demand"].next_month_forecasts
        filename = "spare_parts_demand_forecasts.csv"
    else:
        raise HTTPException(status_code=400, detail=f"Unsupported export_type '{export_type}'.")

    return Response(
        content=df.to_csv(index=False),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
