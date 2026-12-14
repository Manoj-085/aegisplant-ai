"""Module 7 & Section 4B/C: Intelligent Inventory Reorder Planner, Cost Optimizer, and Risk Analyzer."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Dict, List

import numpy as np
import pandas as pd

from src.config import COST_ASSUMPTIONS, SERVICE_LEVEL_Z
from src.data.synthetic_generator import REFERENCE_DATE


@dataclass
class InventoryOptimizationBundle:
    reorder_plan: pd.DataFrame
    cost_summary: Dict[str, float]
    risk_matrix: pd.DataFrame
    assumptions: Dict[str, float]


def optimize_inventory_and_costs(
    spare_parts: pd.DataFrame,
    machines: pd.DataFrame,
    next_month_forecasts: pd.DataFrame,
    historical_demand: pd.DataFrame,
    reorder_decisions: pd.DataFrame | None = None,
    lead_time_delay_days: int = 0,
    inventory_shock_pct: float = 0.0,
    forecast_rmse: float = 1.0,
    reference_date: date = REFERENCE_DATE,
) -> InventoryOptimizationBundle:
    """Compute Safety Stock, ROP, shortage dates, reorder quantities, and cost savings."""
    machine_map = machines.set_index("machine_id").to_dict("index")
    forecast_map = next_month_forecasts.set_index("part_id").to_dict("index")

    decision_map: Dict[str, dict] = {}
    if reorder_decisions is not None and not reorder_decisions.empty:
        decision_map = reorder_decisions.set_index("part_id").to_dict("index")

    # Compute per-part demand std dev from history
    hist_stats = (
        historical_demand.groupby("part_id")["quantity_consumed"]
        .agg(["mean", "std"])
        .fillna(0.5)
        .to_dict("index")
    )

    rows: List[dict] = []
    current_inv_val = 0.0
    recommended_inv_val = 0.0
    avoided_expedite_cost = 0.0
    avoided_downtime_cost = 0.0
    total_po_spend = 0.0

    for _, p in spare_parts.iterrows():
        p_id = str(p["part_id"])
        m_id = str(p["machine_id"])
        m_info = machine_map.get(m_id, {"machine_name": m_id, "criticality": "Medium", "downtime_cost_per_hr": 3000.0, "est_repair_hours": 4.0})
        crit = str(m_info["criticality"])
        f_info = forecast_map.get(p_id, {})

        base_stock = int(p["available_quantity"])
        avail_qty = max(0, int(round(base_stock * (1.0 + inventory_shock_pct / 100.0))))
        min_stock = int(p["min_stock_level"])
        unit_price = float(p["unit_price"])
        base_lt = int(p["vendor_lead_time_days"])
        eff_lt = max(1, base_lt + int(lead_time_delay_days))

        monthly_forecast = float(f_info.get("predicted_next_month", p["historical_avg_monthly"]))
        daily_demand = max(0.03, monthly_forecast / 30.0)

        part_std_month = max(float(hist_stats.get(p_id, {}).get("std", 1.0)), forecast_rmse)
        daily_std = part_std_month / np.sqrt(30.0)
        lt_std = eff_lt * COST_ASSUMPTIONS["lead_time_std_ratio"]

        z = SERVICE_LEVEL_Z.get(crit, 1.28)
        safety_stock = int(np.ceil(z * np.sqrt(eff_lt * (daily_std ** 2) + (daily_demand ** 2) * (lt_std ** 2))))
        safety_stock = max(1, safety_stock)

        reorder_point = int(np.ceil(daily_demand * eff_lt + safety_stock))
        # Target inventory = ROP + 1 review cycle (30 days) of AI-forecasted demand
        target_stock = int(np.ceil(reorder_point + daily_demand * COST_ASSUMPTIONS["review_cycle_days"]))

        days_of_supply = round(avail_qty / daily_demand, 1) if daily_demand > 0 else 999.0
        potential_shortage_dt = (reference_date + timedelta(days=int(round(days_of_supply)))).isoformat()

        days_until_rop = (avail_qty - reorder_point) / daily_demand
        if avail_qty <= reorder_point:
            suggested_reorder_dt = "IMMEDIATE"
        else:
            suggested_reorder_dt = (reference_date + timedelta(days=int(max(0, round(days_until_rop))))).isoformat()

        emergency_warning = days_of_supply < eff_lt or avail_qty <= 1
        recommended_qty = max(0, target_stock - avail_qty) if avail_qty <= reorder_point else 0
        # Ensure at least min replenishment batch if below min stock
        if avail_qty < min_stock and recommended_qty == 0:
            recommended_qty = max(1, target_stock - avail_qty)

        procurement_cost = round(recommended_qty * unit_price, 2)
        total_po_spend += procurement_cost

        # Determine stock status & overstock check
        if avail_qty == 0:
            stock_status = "Stockout"
        elif emergency_warning:
            stock_status = "Critical Shortage"
        elif avail_qty <= reorder_point:
            stock_status = "Low Stock / Reorder"
        elif avail_qty > target_stock * 1.65:
            stock_status = "Overstocked"
        else:
            stock_status = "Healthy"

        # Cost optimization accounting
        current_inv_val += avail_qty * unit_price
        # Ideal target average inventory value (safety_stock + 0.5 * cycle_demand)
        ideal_avg_units = safety_stock + 0.5 * monthly_forecast
        recommended_inv_val += min(avail_qty, ideal_avg_units) * unit_price if avail_qty > target_stock * 1.65 else max(avail_qty, ideal_avg_units) * unit_price * 0.85

        if emergency_warning:
            # Avoided 40% expedite surcharge on next-month units + partial downtime risk mitigation
            shortage_units = max(1.0, monthly_forecast - avail_qty)
            avoided_expedite_cost += shortage_units * unit_price * COST_ASSUMPTIONS["emergency_expedite_surcharge"]
            dt_risk_hrs = min(float(m_info.get("est_repair_hours", 4.0)), 6.0)
            avoided_downtime_cost += float(m_info.get("downtime_cost_per_hr", 3000.0)) * dt_risk_hrs * 0.45

        dec_row = decision_map.get(p_id, {})
        manager_decision = dec_row.get("decision", "Pending")
        approved_qty = int(dec_row.get("approved_qty", recommended_qty))
        decision_notes = dec_row.get("notes", "")

        rows.append({
            "part_id": p_id,
            "part_name": p["part_name"],
            "category": p["category"],
            "machine_id": m_id,
            "machine_name": m_info["machine_name"],
            "machine_criticality": crit,
            "supplier_name": p["supplier_name"],
            "available_quantity": avail_qty,
            "min_stock_level": min_stock,
            "unit_price": unit_price,
            "inventory_value": round(avail_qty * unit_price, 2),
            "vendor_lead_time_days": eff_lt,
            "predicted_monthly_demand": round(monthly_forecast, 2),
            "expected_lead_time_demand": round(daily_demand * eff_lt, 2),
            "safety_stock": safety_stock,
            "reorder_point": reorder_point,
            "target_stock": target_stock,
            "days_of_supply": days_of_supply,
            "potential_shortage_date": potential_shortage_dt,
            "suggested_reorder_date": suggested_reorder_dt,
            "emergency_warning": emergency_warning,
            "stock_status": stock_status,
            "recommended_reorder_qty": recommended_qty,
            "procurement_cost_est": procurement_cost,
            "manager_decision": manager_decision,
            "approved_qty": approved_qty,
            "decision_notes": decision_notes,
        })

    plan_df = pd.DataFrame(rows).sort_values(
        ["emergency_warning", "recommended_reorder_qty", "days_of_supply"],
        ascending=[False, False, True],
    ).reset_index(drop=True)

    carrying_rate = COST_ASSUMPTIONS["annual_carrying_cost_rate"]
    current_carrying_annual = round(current_inv_val * carrying_rate, 2)
    # Excess inventory carrying cost comes from Overstocked parts
    overstocked_excess_val = float(
        plan_df[plan_df["stock_status"] == "Overstocked"].apply(
            lambda r: max(0.0, (r["available_quantity"] - r["target_stock"]) * r["unit_price"]), axis=1
        ).sum()
    )
    optimized_inv_val = max(0.0, current_inv_val - overstocked_excess_val)
    optimized_carrying_annual = round(optimized_inv_val * carrying_rate, 2)
    carrying_savings_annual = round(current_carrying_annual - optimized_carrying_annual, 2)

    cost_summary = {
        "current_inventory_value": round(current_inv_val, 2),
        "recommended_inventory_value": round(optimized_inv_val, 2),
        "excess_overstock_value": round(overstocked_excess_val, 2),
        "current_annual_carrying_cost": current_carrying_annual,
        "recommended_annual_carrying_cost": optimized_carrying_annual,
        "annual_carrying_savings": carrying_savings_annual,
        "recommended_po_spend": round(total_po_spend, 2),
        "avoided_emergency_procurement_cost": round(avoided_expedite_cost, 2),
        "estimated_avoided_downtime_cost": round(avoided_downtime_cost, 2),
        "total_projected_annual_benefit": round(carrying_savings_annual + avoided_expedite_cost + avoided_downtime_cost, 2),
    }

    # Risk Analysis Matrix (Section 4C)
    risk_rows = []
    for _, r in plan_df.iterrows():
        lead_risk = min(1.0, r["vendor_lead_time_days"] / 30.0)
        stock_risk = 1.0 if r["emergency_warning"] else (0.65 if r["available_quantity"] <= r["reorder_point"] else 0.15)
        crit_risk = {"Critical": 1.0, "High": 0.75, "Medium": 0.5, "Low": 0.25}.get(r["machine_criticality"], 0.5)
        supply_risk_score = round((0.45 * stock_risk + 0.30 * lead_risk + 0.25 * crit_risk) * 100.0, 1)
        risk_rows.append({
            "part_id": r["part_id"],
            "part_name": r["part_name"],
            "machine_id": r["machine_id"],
            "machine_criticality": r["machine_criticality"],
            "supplier_name": r["supplier_name"],
            "vendor_lead_time_days": r["vendor_lead_time_days"],
            "days_of_supply": r["days_of_supply"],
            "predicted_monthly_demand": r["predicted_monthly_demand"],
            "supply_risk_score": supply_risk_score,
            "vulnerability_reason": (
                "Critical machine + stockout imminent inside lead time"
                if r["emergency_warning"]
                else ("Long vendor lead time (>20d)" if r["vendor_lead_time_days"] >= 20 else "Moderate consumption risk")
            ),
        })
    risk_df = pd.DataFrame(risk_rows).sort_values("supply_risk_score", ascending=False).reset_index(drop=True)

    return InventoryOptimizationBundle(
        reorder_plan=plan_df,
        cost_summary=cost_summary,
        risk_matrix=risk_df,
        assumptions=COST_ASSUMPTIONS,
    )
