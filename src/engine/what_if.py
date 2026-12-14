"""Section 4A: What-If Scenario Simulator for Maintenance and Inventory."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List

import pandas as pd

from src.config import COST_ASSUMPTIONS
from src.engine.inventory_optimizer import InventoryOptimizationBundle, optimize_inventory_and_costs
from src.engine.prioritizer import compute_maintenance_priorities
from src.ml.demand_forecaster import DemandForecastBundle, train_and_forecast_demand
from src.ml.predictive_maintenance import PredictiveMaintenanceBundle, train_and_predict_maintenance


@dataclass
class SimulationResult:
    demand_bundle: DemandForecastBundle
    pm_bundle: PredictiveMaintenanceBundle
    priorities: pd.DataFrame
    inventory_bundle: InventoryOptimizationBundle
    delta_summary: Dict[str, float | int]


def run_what_if_simulation(
    data: Dict[str, pd.DataFrame],
    baseline_priorities: pd.DataFrame,
    baseline_inventory: InventoryOptimizationBundle,
    supplier_delay_days: int = 0,
    demand_change_pct: float = 0.0,
    forced_failed_machines: List[str] | None = None,
    inventory_shock_pct: float = 0.0,
    weekly_tech_hours: float = COST_ASSUMPTIONS["default_weekly_tech_hours"],
) -> SimulationResult:
    """Re-execute ML + optimization pipeline under manager-defined operational shocks."""
    demand_mult = max(0.5, 1.0 + demand_change_pct / 100.0)
    forced_set = set(forced_failed_machines or [])

    sim_demand = train_and_forecast_demand(
        data["historical_demand"],
        data["spare_parts"],
        data["production_schedules"],
        demand_multiplier=demand_mult,
    )
    sim_pm = train_and_predict_maintenance(
        data["sensor_readings"],
        data["machines"],
        forced_failed_machines=forced_set,
    )
    sim_inv = optimize_inventory_and_costs(
        spare_parts=data["spare_parts"],
        machines=data["machines"],
        next_month_forecasts=sim_demand.next_month_forecasts,
        historical_demand=data["historical_demand"],
        reorder_decisions=data.get("reorder_decisions"),
        lead_time_delay_days=supplier_delay_days,
        inventory_shock_pct=inventory_shock_pct,
        forecast_rmse=sim_demand.best_metrics["RMSE"],
    )

    # Adjust spare_parts copy so prioritizer reflects simulated inventory shock
    sim_parts = data["spare_parts"].copy()
    sim_parts["available_quantity"] = (
        (sim_parts["available_quantity"] * (1.0 + inventory_shock_pct / 100.0))
        .round()
        .clip(lower=0)
        .astype(int)
    )

    sim_prio = compute_maintenance_priorities(
        machine_predictions=sim_pm.machine_predictions,
        spare_parts=sim_parts,
        work_orders=data["work_orders"],
        weekly_tech_hours=weekly_tech_hours,
    )

    base_emerg = int(baseline_inventory.reorder_plan["emergency_warning"].sum())
    sim_emerg = int(sim_inv.reorder_plan["emergency_warning"].sum())
    base_crit = int((baseline_priorities["priority_band"] == "CRITICAL").sum())
    sim_crit = int((sim_prio["priority_band"] == "CRITICAL").sum())
    base_deferred = int((baseline_priorities["resource_allocation"] == "Deferred (Tech Capacity Limit)").sum())
    sim_deferred = int((sim_prio["resource_allocation"] == "Deferred (Tech Capacity Limit)").sum())

    delta_summary = {
        "baseline_emergency_parts": base_emerg,
        "simulated_emergency_parts": sim_emerg,
        "delta_emergency_parts": sim_emerg - base_emerg,
        "baseline_critical_machines": base_crit,
        "simulated_critical_machines": sim_crit,
        "delta_critical_machines": sim_crit - base_crit,
        "baseline_deferred_tasks": base_deferred,
        "simulated_deferred_tasks": sim_deferred,
        "simulated_po_spend": sim_inv.cost_summary["recommended_po_spend"],
        "delta_po_spend": round(
            sim_inv.cost_summary["recommended_po_spend"] - baseline_inventory.cost_summary["recommended_po_spend"], 2
        ),
        "simulated_downtime_exposure": float(sim_prio["expected_loss_exposure"].sum()),
        "delta_downtime_exposure": round(
            float(sim_prio["expected_loss_exposure"].sum() - baseline_priorities["expected_loss_exposure"].sum()), 2
        ),
    }

    return SimulationResult(
        demand_bundle=sim_demand,
        pm_bundle=sim_pm,
        priorities=sim_prio,
        inventory_bundle=sim_inv,
        delta_summary=delta_summary,
    )
