"""Module 8: Grounded Natural-Language AI Planning Assistant."""

from __future__ import annotations

import re
from typing import Any, Dict

import pandas as pd


def answer_planning_question(
    question: str,
    priorities: pd.DataFrame,
    pm_bundle: Any,
    demand_bundle: Any,
    inv_bundle: Any,
) -> str:
    """Answer manager questions strictly from live ML predictions, inventory, and optimization outputs."""
    q = (question or "").strip()
    if not q:
        return "Please enter a question about machine risk, spare parts shortages, reorder actions, or cost savings."
    ql = q.lower()

    # Check for specific Machine ID (e.g., M001)
    m_match = re.search(r"\b(m\d{3})\b", ql)
    if m_match:
        m_id = m_match.group(1).upper()
        if m_id in pm_bundle.machine_explanations:
            exp = pm_bundle.machine_explanations[m_id]
            p_row = priorities[priorities["machine_id"] == m_id].iloc[0]
            linked_parts = inv_bundle.reorder_plan[inv_bundle.reorder_plan["machine_id"] == m_id]
            parts_lines = "\n".join(
                f"- **{r['part_id']} ({r['part_name']})**: {r['available_quantity']} in stock, "
                f"Reorder Point {r['reorder_point']}, Predicted 30d demand {r['predicted_monthly_demand']:.1f}, "
                f"Status: **{r['stock_status']}**"
                for _, r in linked_parts.iterrows()
            )
            drivers = "\n".join(f"- {d}" for d in exp["influencing_data"])
            return (
                f"### Machine {m_id} — {exp['machine_name']} ({p_row['priority_band']} Priority, Score {p_row['priority_score']}/100)\n\n"
                f"**AI Prediction:** {exp['what_predicted']}\n\n"
                f"**Why it is ranked #{int(p_row['priority_rank'])}:** {p_row['priority_explanation']}\n\n"
                f"**Top Sensor & History Drivers:**\n{drivers}\n\n"
                f"**Linked Spare Parts Readiness:**\n{parts_lines if parts_lines else '- No linked spare parts registered.'}\n\n"
                f"**Recommended Action:** {exp['recommended_action']}\n"
                f"**Risk if Ignored:** {exp['consequence_if_ignored']}"
            )
        return f"Machine `{m_id}` was not found in the active plant registry."

    # Check for specific Part ID (e.g., SP001)
    sp_match = re.search(r"\b(sp\d{3})\b", ql)
    if sp_match:
        p_id = sp_match.group(1).upper()
        if p_id in demand_bundle.part_explanations:
            exp = demand_bundle.part_explanations[p_id]
            r = inv_bundle.reorder_plan[inv_bundle.reorder_plan["part_id"] == p_id].iloc[0]
            drivers = "\n".join(f"- {d}" for d in exp["influencing_data"])
            return (
                f"### Spare Part {p_id} — {exp['part_name']} (Machine {exp['machine_id']})\n\n"
                f"- **Current Stock:** {r['available_quantity']} units | **Reorder Point:** {r['reorder_point']} | **Safety Stock:** {r['safety_stock']}\n"
                f"- **Predicted Next-Month Demand:** {exp['predicted_qty']:.1f} units (90% CI: {exp['lower_90']:.1f}–{exp['upper_90']:.1f})\n"
                f"- **Vendor Lead Time:** {r['vendor_lead_time_days']} days ({r['supplier_name']})\n"
                f"- **Suggested Reorder:** {r['recommended_reorder_qty']} units (Est. \\${r['procurement_cost_est']:,.2f}) — Reorder Date: **{r['suggested_reorder_date']}**\n\n"
                f"**Key Forecast Drivers:**\n{drivers}\n\n"
                f"**Action:** {exp['recommended_action']}"
            )
        return f"Spare part `{p_id}` was not found in inventory."

    # Intent: Immediate / highest failure risk machines
    if any(k in ql for k in ["immediate", "critical", "highest failure", "high risk", "which machine", "priorit"]):
        top = priorities.head(5)
        lines = "\n".join(
            f"{int(r['priority_rank'])}. **{r['machine_id']} — {r['machine_name']}** "
            f"| Priority: **{r['priority_band']} ({r['priority_score']}/100)** "
            f"| Failure Risk: **{r['failure_prob_pct']:.1f}%** "
            f"| Parts: `{r['parts_readiness']}` "
            f"| Action: {r['recommended_action']}"
            for _, r in top.iterrows()
        )
        return (
            f"### Top Priority Machines Requiring Maintenance Attention\n\n"
            f"Based on the calibrated **{pm_bundle.best_model_name}** model and multi-factor priority scoring:\n\n"
            f"{lines}\n\n"
            f"*Tip: Ask `'Why is M001 marked critical?'` for full sensor-level explainability.*"
        )

    # Intent: Spare parts running out / reorder urgently / shortages
    if any(k in ql for k in ["run out", "shortage", "reorder", "urgent", "stockout", "out of stock", "next month"]):
        urgent = inv_bundle.reorder_plan[inv_bundle.reorder_plan["recommended_reorder_qty"] > 0].head(7)
        if urgent.empty:
            return "All registered spare parts currently exceed their AI-calculated Reorder Points."
        lines = "\n".join(
            f"- **{r['part_id']} ({r['part_name']})** for `{r['machine_id']}`: "
            f"Stock **{r['available_quantity']}**, 30d Forecast **{r['predicted_monthly_demand']:.1f}**, "
            f"Days of Supply **{r['days_of_supply']}d** vs Lead Time **{r['vendor_lead_time_days']}d** -> "
            f"Order **{r['recommended_reorder_qty']} units** (\\${r['procurement_cost_est']:,.0f}, {r['suggested_reorder_date']})"
            for _, r in urgent.iterrows()
        )
        total_po = float(urgent["procurement_cost_est"].sum())
        return (
            f"### Urgent Spare Parts Shortages & Reorder Plan\n\n"
            f"Forecasted via **{demand_bundle.best_model_name}** (validation RMSE: {demand_bundle.best_metrics['RMSE']}):\n\n"
            f"{lines}\n\n"
            f"**Total Urgent PO Value (top {len(urgent)} parts):** \\${total_po:,.2f}"
        )

    # Intent: Supplier delivery delay impact
    if any(k in ql for k in ["supplier", "delay", "lead time", "vendor"]):
        df = inv_bundle.reorder_plan.copy()
        at_risk_now = int(df["emergency_warning"].sum())
        # Evaluate +7 day delay analytically on current daily burn
        daily_burn = (df["predicted_monthly_demand"] / 30.0).clip(lower=0.03)
        at_risk_7d = int((df["days_of_supply"] < (df["vendor_lead_time_days"] + 7)).sum())
        newly_exposed = df[(~df["emergency_warning"]) & (df["days_of_supply"] < (df["vendor_lead_time_days"] + 7))]
        exposed_names = ", ".join(f"{r['part_id']} ({r['part_name']})" for _, r in newly_exposed.head(5).iterrows())
        return (
            f"### Supplier Delivery Delay Impact Analysis\n\n"
            f"- **Baseline Emergency Warnings:** {at_risk_now} parts have days-of-supply shorter than vendor lead time.\n"
            f"- **If Vendor Deliveries Slip by +7 Days:** Parts in emergency exposure rise from **{at_risk_now}** to **{at_risk_7d}**.\n"
            f"- **Newly Exposed Parts:** {exposed_names if exposed_names else 'None beyond current critical list.'}\n\n"
            f"**Recommendation:** Issue POs immediately for parts with lead times >= 20 days (e.g., Fanuc, Bosch Rexroth, SKF) and use the **What-If Simulator** tab to stress-test +10 to +21 day delays."
        )

    # Intent: Cost reduction / carrying costs
    if any(k in ql for k in ["cost", "carrying", "saving", "money", "budget", "overstock"]):
        cs = inv_bundle.cost_summary
        overstock = inv_bundle.reorder_plan[inv_bundle.reorder_plan["stock_status"] == "Overstocked"]
        ov_list = ", ".join(f"{r['part_id']} ({r['available_quantity']} vs target {r['target_stock']})" for _, r in overstock.iterrows())
        return (
            f"### Inventory Carrying & Downtime Cost Optimization\n\n"
            f"- **Current Inventory Value:** \\${cs['current_inventory_value']:,.2f} "
            f"(Annual Carrying Cost @ 22%: \\${cs['current_annual_carrying_cost']:,.2f})\n"
            f"- **Overstocked Excess Capital:** \\${cs['excess_overstock_value']:,.2f} "
            f"({ov_list if ov_list else 'None'})\n"
            f"- **Projected Annual Carrying Cost Savings:** \\${cs['annual_carrying_savings']:,.2f}\n"
            f"- **Avoided Emergency Expedite Premiums (40% surcharge):** \\${cs['avoided_emergency_procurement_cost']:,.2f}\n"
            f"- **Avoided Unplanned Downtime Exposure:** \\${cs['estimated_avoided_downtime_cost']:,.2f}\n"
            f"- **Total Projected Annual Value:** **\\${cs['total_projected_annual_benefit']:,.2f}**\n\n"
            f"**How to reduce carrying costs:** Pause replenishment on overstocked slow-movers (`{ov_list if ov_list else 'slow-moving SKUs'}`) while reallocating capital to critical lead-time bottlenecks."
        )

    # Intent: Model accuracy / evaluation
    if any(k in ql for k in ["accuracy", "model", "r2", "rmse", "mae", "roc", "f1", "eval"]):
        dm = demand_bundle.best_metrics
        pm = pm_bundle.best_metrics
        return (
            f"### AI/ML Model Evaluation Summary (Out-of-Time Validation)\n\n"
            f"**1. Demand Forecasting Winner:** `{demand_bundle.best_model_name}`\n"
            f"- MAE: **{dm['MAE']}** | RMSE: **{dm['RMSE']}** | R²: **{dm['R2']}**\n\n"
            f"**2. Predictive Maintenance Winner:** `{pm_bundle.best_model_name}`\n"
            f"- Accuracy: **{pm['Accuracy']}** | Precision: **{pm['Precision']}** | Recall: **{pm['Recall']}** | F1: **{pm['F1_Score']}** | ROC-AUC: **{pm['ROC_AUC']}**"
        )

    # Default executive brief grounded in live totals
    crit_cnt = int((priorities["priority_band"] == "CRITICAL").sum())
    emerg_cnt = int(inv_bundle.reorder_plan["emergency_warning"].sum())
    cs = inv_bundle.cost_summary
    top_m = priorities.iloc[0]
    return (
        f"### Live Plant Decision Summary\n\n"
        f"- **Critical Machines:** {crit_cnt} (Top priority: **{top_m['machine_id']} {top_m['machine_name']}**, score {top_m['priority_score']}/100, {top_m['failure_prob_pct']:.1f}% failure risk)\n"
        f"- **Emergency Spare Parts Alerts:** {emerg_cnt} parts below vendor lead-time coverage\n"
        f"- **Recommended PO Investment:** \\${cs['recommended_po_spend']:,.2f} | **Projected Annual Benefit:** \\${cs['total_projected_annual_benefit']:,.2f}\n\n"
        f"Try asking specific questions such as:\n"
        f"- *Which machines require immediate maintenance?*\n"
        f"- *Which spare parts may run out next month?*\n"
        f"- *Why is M001 marked critical?*\n"
        f"- *What happens if the supplier delivery is delayed?*\n"
        f"- *How can inventory carrying costs be reduced?*"
    )
