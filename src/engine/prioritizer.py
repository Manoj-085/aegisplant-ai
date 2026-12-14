"""Module 6: Transparent, Explainable Maintenance Prioritization Engine."""

from __future__ import annotations

from typing import Dict, List

import numpy as np
import pandas as pd

from src.config import COST_ASSUMPTIONS, CRITICALITY_WEIGHTS, PRIORITY_BANDS


def _priority_band(score: float) -> tuple[str, str]:
    for threshold, band, label in PRIORITY_BANDS:
        if score >= threshold:
            return band, label
    return "LOW", "Routine inspection — continue standard condition monitoring"


def compute_maintenance_priorities(
    machine_predictions: pd.DataFrame,
    spare_parts: pd.DataFrame,
    work_orders: pd.DataFrame,
    weekly_tech_hours: float = COST_ASSUMPTIONS["default_weekly_tech_hours"],
) -> pd.DataFrame:
    """Rank all machines using a transparent, auditable 0-100 multi-factor priority score.

    Formula weights (sum = 100 pts):
    - Failure Probability Score (0-35): calibrated 14-day failure risk * 35
    - Production & Downtime Impact (0-25): 15 * criticality_weight + 10 * normalized downtime $/hr
    - Repair Urgency & PM Overdue (0-18): days since PM (up to 90d) + prior failure frequency
    - Spare Parts Readiness Risk (0-12): shortage/low-stock penalty on linked critical parts
    - Open Work Order & Resource Fit (0-10): open breakdown/PM backlog & repair efficiency
    """
    if machine_predictions.empty:
        return pd.DataFrame()

    max_dt_cost = max(1.0, float(machine_predictions["downtime_cost_per_hr"].max()))
    parts_by_machine = spare_parts.groupby("machine_id")
    open_wos = work_orders[work_orders["status"].isin(["Open", "Scheduled"])]
    open_wo_counts = open_wos.groupby("machine_id")["work_order_id"].count().to_dict()
    open_bd_counts = open_wos[open_wos["order_type"] == "Breakdown"].groupby("machine_id")["work_order_id"].count().to_dict()

    rows: List[dict] = []
    for _, m in machine_predictions.iterrows():
        m_id = str(m["machine_id"])
        fail_prob = float(m["failure_probability"])
        crit = str(m["criticality"])
        crit_w = CRITICALITY_WEIGHTS.get(crit, 0.5)
        dt_cost = float(m["downtime_cost_per_hr"])
        days_pm = float(m["days_since_last_pm"])
        prev_fails = int(m["previous_failures"])
        est_hrs = float(m["est_repair_hours"])

        # Component 1: Failure probability (0 - 35)
        pts_failure = 35.0 * fail_prob

        # Component 2: Criticality & production downtime impact (0 - 25)
        pts_impact = 15.0 * crit_w + 10.0 * (dt_cost / max_dt_cost)

        # Component 3: Repair urgency (0 - 18)
        pm_overdue_ratio = min(1.0, days_pm / 90.0)
        fail_hist_ratio = min(1.0, prev_fails / 4.0)
        pts_urgency = 11.0 * pm_overdue_ratio + 7.0 * fail_hist_ratio

        # Component 4: Spare parts availability / bottleneck risk (0 - 12)
        if m_id in parts_by_machine.groups:
            m_parts = parts_by_machine.get_group(m_id)
            shortage_parts = m_parts[m_parts["available_quantity"] < m_parts["min_stock_level"]]
            critical_zero = m_parts[m_parts["available_quantity"] <= 1]
            part_readiness = "Blocked / Low Stock" if not shortage_parts.empty else "Ready in Stock"
            part_shortage_names = ", ".join(shortage_parts["part_id"].tolist()) if not shortage_parts.empty else "None"
            pts_parts = min(12.0, 5.0 * len(shortage_parts) + 4.0 * len(critical_zero))
            max_part_lt = int(m_parts["vendor_lead_time_days"].max())
        else:
            part_readiness = "No Linked Parts"
            part_shortage_names = "None"
            pts_parts = 0.0
            max_part_lt = 0

        # Component 5: Active backlog & breakdown urgency (0 - 10)
        has_open_bd = open_bd_counts.get(m_id, 0) > 0
        has_open_wo = open_wo_counts.get(m_id, 0) > 0
        pts_backlog = 10.0 if has_open_bd else (5.0 if has_open_wo else 1.5)

        total_score = round(min(100.0, pts_failure + pts_impact + pts_urgency + pts_parts + pts_backlog), 1)
        band, action_text = _priority_band(total_score)

        # Consequence of delay (8-hour unplanned stoppage benchmark)
        expected_downtime_exposure = round(dt_cost * est_hrs * fail_prob, 0)

        explanation = (
            f"Score {total_score}/100 = Failure Risk ({pts_failure:.1f}/35) + "
            f"Production Impact ({pts_impact:.1f}/25) + Urgency/PM Overdue ({pts_urgency:.1f}/18) + "
            f"Parts Bottleneck ({pts_parts:.1f}/12) + Work Order Backlog ({pts_backlog:.1f}/10). "
            f"Key driver: {m.get('primary_risk_driver', 'Telemetry wear')}."
        )

        rows.append({
            "machine_id": m_id,
            "machine_name": m["machine_name"],
            "production_line": m["production_line"],
            "criticality": crit,
            "failure_prob_pct": float(m["failure_prob_pct"]),
            "risk_level": m["risk_level"],
            "downtime_cost_per_hr": dt_cost,
            "est_repair_hours": est_hrs,
            "expected_loss_exposure": expected_downtime_exposure,
            "parts_readiness": part_readiness,
            "shortage_part_ids": part_shortage_names,
            "max_part_lead_days": max_part_lt,
            "pts_failure": round(pts_failure, 1),
            "pts_impact": round(pts_impact, 1),
            "pts_urgency": round(pts_urgency, 1),
            "pts_parts": round(pts_parts, 1),
            "pts_backlog": round(pts_backlog, 1),
            "priority_score": total_score,
            "priority_band": band,
            "recommended_action": action_text,
            "priority_explanation": explanation,
        })

    ranked = pd.DataFrame(rows).sort_values(["priority_score", "failure_prob_pct"], ascending=False).reset_index(drop=True)
    ranked.insert(0, "priority_rank", range(1, len(ranked) + 1))

    # Resource-constrained scheduling under weekly technician hours
    remaining_hrs = float(weekly_tech_hours)
    schedule_slots: List[str] = []
    cum_hrs: List[float] = []
    running = 0.0
    for _, r in ranked.iterrows():
        hrs = float(r["est_repair_hours"])
        if r["priority_band"] in ("CRITICAL", "HIGH", "MEDIUM") and remaining_hrs >= hrs:
            remaining_hrs -= hrs
            running += hrs
            if r["parts_readiness"] == "Blocked / Low Stock":
                schedule_slots.append("This Week (Expedite Parts First)")
            else:
                schedule_slots.append("Scheduled This Week")
        elif r["priority_band"] == "LOW":
            schedule_slots.append("Routine Next Cycle")
        else:
            schedule_slots.append("Deferred (Tech Capacity Limit)")
        cum_hrs.append(round(running, 1))

    ranked["resource_allocation"] = schedule_slots
    ranked["cumulative_tech_hours"] = cum_hrs
    return ranked
