"""Executive Report Generator (Markdown & CSV exports) for AegisPlant AI."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict

import pandas as pd


def generate_executive_markdown_report(
    machines: pd.DataFrame,
    spare_parts: pd.DataFrame,
    priorities: pd.DataFrame,
    demand_bundle: Any,
    pm_bundle: Any,
    inv_bundle: Any,
    is_synthetic: bool = True,
) -> str:
    """Create a structured, audit-ready executive maintenance & procurement report."""
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    cs = inv_bundle.cost_summary
    dm = demand_bundle.best_metrics
    pm = pm_bundle.best_metrics

    top_machines = priorities.head(8)
    urgent_parts = inv_bundle.reorder_plan[inv_bundle.reorder_plan["recommended_reorder_qty"] > 0].head(10)

    lines = [
        "# AegisPlant AI — Executive Maintenance & Spare Parts Planning Report",
        f"**Generated:** {now_str} | **Data Provenance:** {'Simulated Synthetic Plant Data' if is_synthetic else 'Production CSV + Plant Database'}",
        "",
        "## 1. Executive KPI Snapshot",
        f"- **Registered Machines:** {len(machines)}",
        f"- **Registered Spare Parts:** {len(spare_parts)}",
        f"- **Current Inventory Valuation:** ${cs['current_inventory_value']:,.2f}",
        f"- **High/Critical Risk Machines:** {int(priorities['priority_band'].isin(['CRITICAL', 'HIGH']).sum())}",
        f"- **Emergency Procurement Alerts:** {int(inv_bundle.reorder_plan['emergency_warning'].sum())} parts below vendor lead-time coverage",
        f"- **Recommended Purchase Orders:** ${cs['recommended_po_spend']:,.2f}",
        f"- **Projected Annual Cost Benefit:** ${cs['total_projected_annual_benefit']:,.2f} "
        f"(Carrying Savings: ${cs['annual_carrying_savings']:,.2f} + Avoided Expedite: ${cs['avoided_emergency_procurement_cost']:,.2f} + Avoided Downtime: ${cs['estimated_avoided_downtime_cost']:,.2f})",
        "",
        "## 2. Maintenance Prioritization Queue (Top Assets)",
        "| Rank | Machine | Line | Priority Band | Score | Failure Risk | Parts Readiness | Resource Plan |",
        "|---:|---|---|---|---:|---:|---|---|",
    ]
    for _, r in top_machines.iterrows():
        lines.append(
            f"| {int(r['priority_rank'])} | {r['machine_id']} - {r['machine_name']} | {r['production_line']} | "
            f"**{r['priority_band']}** | {r['priority_score']}/100 | {r['failure_prob_pct']:.1f}% | "
            f"{r['parts_readiness']} | {r['resource_allocation']} |"
        )

    lines.extend([
        "",
        "## 3. Urgent Spare Parts Reorder Plan",
        "| Part ID | Part Name | Machine | Stock | 30d Forecast | Safety Stock | Reorder Point | Order Qty | Est. Cost | Reorder Date | Status |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---|---|",
    ])
    for _, r in urgent_parts.iterrows():
        lines.append(
            f"| {r['part_id']} | {r['part_name']} | {r['machine_id']} | {r['available_quantity']} | "
            f"{r['predicted_monthly_demand']:.1f} | {r['safety_stock']} | {r['reorder_point']} | "
            f"**{r['recommended_reorder_qty']}** | ${r['procurement_cost_est']:,.2f} | {r['suggested_reorder_date']} | {r['manager_decision']} |"
        )

    lines.extend([
        "",
        "## 4. AI/ML Model Validation Metrics (Out-of-Time Evaluation)",
        f"- **Demand Forecasting Selected Model:** `{demand_bundle.best_model_name}` — MAE: `{dm['MAE']}`, RMSE: `{dm['RMSE']}`, R²: `{dm['R2']}`",
        f"- **Predictive Maintenance Selected Model:** `{pm_bundle.best_model_name}` — Accuracy: `{pm['Accuracy']}`, Precision: `{pm['Precision']}`, Recall: `{pm['Recall']}`, F1: `{pm['F1_Score']}`, ROC-AUC: `{pm['ROC_AUC']}`",
        "",
        "## 5. Transparent Cost Assumptions",
        f"- Annual Inventory Carrying Rate: {inv_bundle.assumptions['annual_carrying_cost_rate']*100:.0f}%",
        f"- Emergency Expedite Surcharge: +{inv_bundle.assumptions['emergency_expedite_surcharge']*100:.0f}%",
        f"- Weekly Technician Capacity Baseline: {inv_bundle.assumptions['default_weekly_tech_hours']:.0f} hrs/week",
    ])
    return "\n".join(lines)
