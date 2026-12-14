"""Deterministic, realistic synthetic manufacturing dataset generator.

Generates interconnected datasets simulating an industrial plant with:
- 16 machines across 4 production lines
- 24 spare parts across 6 suppliers with realistic lead times and shortages/overstocks
- 30 months of monthly spare parts demand + 6 future production schedule months
- 365 days of daily equipment sensor readings per machine (5,840 records)
- Maintenance work orders linked to breakdowns, preventive PMs, and spare consumption

All records are explicitly flagged with `is_synthetic=1` so the UI and reports
clearly distinguish simulated data from uploaded production CSVs.
"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd

from src.config import MACHINE_BASELINES, RAW_DATA_DIR

REFERENCE_DATE = date(2026, 12, 14)


def _month_starts(start_ym: Tuple[int, int], count: int) -> List[date]:
    """Return `count` first-of-month dates starting from (year, month)."""
    y, m = start_ym
    out: List[date] = []
    for _ in range(count):
        out.append(date(y, m, 1))
        m += 1
        if m > 12:
            m = 1
            y += 1
    return out


def generate_all_synthetic_data(
    output_dir: Path = RAW_DATA_DIR,
    seed: int = 42,
    save_csv: bool = True,
) -> Dict[str, pd.DataFrame]:
    """Generate all interconnected synthetic manufacturing datasets."""
    rng = np.random.default_rng(seed)

    # 1. Asset / Machine Master Data (16 machines)
    machine_specs = [
        ("M001", "CNC Precision Spindle #1", "CNC Machining Center", "Line A - Precision Machining", "Critical", 8500.0, "2020-03-15", 19420, 4, 96, 8.0, "severe_degrade"),
        ("M002", "CNC 5-Axis Mill #2", "CNC Machining Center", "Line A - Precision Machining", "High", 5600.0, "2021-07-10", 14850, 2, 58, 6.0, "moderate_wear"),
        ("M003", "CNC Lathe Cell #3", "CNC Machining Center", "Line A - Precision Machining", "High", 4900.0, "2022-05-20", 11200, 1, 24, 4.0, "healthy"),
        ("M004", "Heavy Hydraulic Press #1", "Hydraulic Press", "Line B - Forming & Molding", "Critical", 7200.0, "2019-11-04", 22150, 3, 84, 7.0, "severe_degrade"),
        ("M005", "Stamping Press #2", "Hydraulic Press", "Line B - Forming & Molding", "High", 4800.0, "2021-02-18", 16400, 2, 52, 5.0, "moderate_wear"),
        ("M006", "Injection Molder #1", "Injection Molder", "Line B - Forming & Molding", "High", 5200.0, "2022-08-12", 10450, 1, 29, 4.5, "healthy"),
        ("M007", "Main Plant Air Compressor #1", "Industrial Compressor", "Line D - Utilities & Packaging", "Critical", 6400.0, "2019-06-22", 24800, 4, 79, 6.5, "high_degrade"),
        ("M008", "Backup Air Compressor #2", "Industrial Compressor", "Line D - Utilities & Packaging", "Medium", 2600.0, "2023-01-15", 7600, 0, 19, 3.5, "healthy"),
        ("M009", "Robotic Spot Welder #1", "Robotic Welder", "Line C - Assembly & Welding", "High", 4400.0, "2021-09-01", 13900, 1, 37, 4.0, "healthy"),
        ("M010", "Robotic Seam Welder #2", "Robotic Welder", "Line C - Assembly & Welding", "High", 4600.0, "2020-10-14", 17300, 3, 66, 5.5, "moderate_wear"),
        ("M011", "Main Assembly Conveyor", "Conveyor Drive", "Line C - Assembly & Welding", "Critical", 5900.0, "2021-04-08", 18200, 2, 41, 4.0, "healthy"),
        ("M012", "Overhead Transfer Conveyor", "Conveyor Drive", "Line C - Assembly & Welding", "Medium", 2900.0, "2020-08-25", 16900, 3, 71, 4.5, "high_degrade"),
        ("M013", "Process Glycol Chiller #1", "Industrial Chiller", "Line D - Utilities & Packaging", "High", 4100.0, "2022-03-11", 12900, 1, 28, 3.5, "healthy"),
        ("M014", "Mold Cooling Chiller #2", "Industrial Chiller", "Line D - Utilities & Packaging", "Medium", 2400.0, "2023-06-05", 6900, 0, 15, 3.0, "healthy"),
        ("M015", "Automated Case Packer #1", "Packaging Line", "Line D - Utilities & Packaging", "Medium", 2800.0, "2022-11-19", 9400, 1, 33, 3.5, "healthy"),
        ("M016", "Palletizing Wrapper #2", "Packaging Line", "Line D - Utilities & Packaging", "Low", 1400.0, "2023-09-10", 5100, 0, 18, 2.5, "healthy"),
    ]

    # 2. Generate 365-day daily sensor telemetry for all 16 machines
    sensor_rows: List[dict] = []
    latest_machine_snapshots: Dict[str, dict] = {}
    days = 365
    start_sensor_date = REFERENCE_DATE - timedelta(days=days - 1)

    for (
        m_id, m_name, m_type, line, crit, dt_cost, install_dt,
        op_hours_now, prev_fails, days_since_pm, est_repair_hrs, health_mode
    ) in machine_specs:
        base = MACHINE_BASELINES[m_type]
        nom_t = base["temp_c"]
        nom_v = base["vib_mms"]
        nom_p = base["pressure_bar"]

        # Historical failure events inside the 365-day window (for labeled PM training)
        fail_days = []
        if prev_fails >= 3:
            fail_days = [95, 215]
        elif prev_fails >= 1:
            fail_days = [165]

        # Build progressive drift leading into historical failures + current state
        running_hours = max(500.0, op_hours_now - days * 14.0)
        last_pm_day = max(0, days - 1 - days_since_pm)

        for d_idx in range(days):
            curr_date = start_sensor_date + timedelta(days=d_idx)
            daily_hrs = float(rng.uniform(11.5, 16.5))
            running_hours += daily_hrs

            # Wear factor from historical failure ramp
            hist_ramp = 0.0
            failure_next_14d = 0
            for fd in fail_days:
                if fd - 21 <= d_idx <= fd:
                    progress = (d_idx - (fd - 21)) / 21.0
                    hist_ramp = max(hist_ramp, progress ** 1.4)
                if fd - 14 <= d_idx <= fd:
                    failure_next_14d = 1

            # Current tail degradation ramp over last 35 days
            tail_ramp = 0.0
            if d_idx >= days - 35:
                p = (d_idx - (days - 35)) / 35.0
                if health_mode == "severe_degrade":
                    tail_ramp = 0.95 * (p ** 1.25)
                    if d_idx >= days - 14:
                        failure_next_14d = 1
                elif health_mode == "high_degrade":
                    tail_ramp = 0.72 * (p ** 1.3)
                    if d_idx >= days - 10:
                        failure_next_14d = 1
                elif health_mode == "moderate_wear":
                    tail_ramp = 0.38 * (p ** 1.2)

            # Reset baseline slightly after PM
            pm_relief = 0.0
            if d_idx >= last_pm_day and health_mode == "healthy":
                pm_relief = -0.05

            degrade = max(hist_ramp, tail_ramp) + pm_relief
            temp = nom_t + degrade * (base["temp_max"] - nom_t) * 1.15 + float(rng.normal(0, 1.4))
            vib = nom_v + degrade * (base["vib_max"] - nom_v) * 1.25 + float(rng.normal(0, 0.22))
            # Pressure either drops (hydraulic/air leak) or spikes slightly under blockage
            p_sign = -1.0 if m_type in ("Hydraulic Press", "Industrial Compressor", "CNC Machining Center") else 1.0
            pressure = nom_p + p_sign * degrade * base["press_dev"] * 1.1 + float(rng.normal(0, base["press_dev"] * 0.08))

            vib = max(0.4, round(vib, 2))
            temp = max(22.0, round(temp, 2))
            pressure = max(0.3, round(pressure, 2))

            row = {
                "reading_date": curr_date.isoformat(),
                "machine_id": m_id,
                "machine_type": m_type,
                "temperature_c": temp,
                "vibration_mms": vib,
                "pressure_bar": pressure,
                "operating_hours_cum": round(running_hours, 1),
                "days_since_last_pm": max(0, d_idx - last_pm_day) if d_idx >= last_pm_day else (d_idx + 45),
                "cumulative_failures": prev_fails if d_idx >= max(fail_days or [0]) else max(0, prev_fails - 1),
                "failure_within_14d": int(failure_next_14d),
                "is_synthetic": 1,
            }
            sensor_rows.append(row)
            if d_idx == days - 1:
                latest_machine_snapshots[m_id] = row

    sensor_df = pd.DataFrame(sensor_rows)

    machine_rows = []
    for (
        m_id, m_name, m_type, line, crit, dt_cost, install_dt,
        op_hours_now, prev_fails, days_since_pm, est_repair_hrs, health_mode
    ) in machine_specs:
        snap = latest_machine_snapshots[m_id]
        last_pm_date = (REFERENCE_DATE - timedelta(days=days_since_pm)).isoformat()
        machine_rows.append({
            "machine_id": m_id,
            "machine_name": m_name,
            "machine_type": m_type,
            "production_line": line,
            "criticality": crit,
            "downtime_cost_per_hr": dt_cost,
            "installation_date": install_dt,
            "operating_hours": op_hours_now,
            "temperature_c": snap["temperature_c"],
            "vibration_mms": snap["vibration_mms"],
            "pressure_bar": snap["pressure_bar"],
            "last_maintenance_date": last_pm_date,
            "previous_failures": prev_fails,
            "est_repair_hours": est_repair_hrs,
            "is_synthetic": 1,
        })
    machines_df = pd.DataFrame(machine_rows)

    # 3. Spare Parts Inventory (24 parts across 6 vendors)
    # Intentionally includes critical shortages, normal parts, and overstocked parts
    part_specs = [
        ("SP001", "Precision Spindle Angular Bearing", "Bearings", "M001", 2, 6, 480.0, "SKF Precision Industrial", 24, 9.2, 0.25),
        ("SP002", "CNC Spindle Servo Drive Module", "Electronics", "M001", 1, 3, 1850.0, "Fanuc Motion Systems", 30, 2.4, 0.12),
        ("SP003", "Coolant High-Pressure Pump Seal", "Seals & Gaskets", "M002", 4, 5, 145.0, "Parker Hannifin Corp", 14, 5.5, 0.18),
        ("SP004", "5-Axis Ball Screw Nut Assembly", "Mechanical", "M002", 3, 3, 920.0, "THK Linear Tech", 21, 2.1, 0.10),
        ("SP005", "Main Ram Hydraulic Seal Kit", "Seals & Gaskets", "M004", 1, 5, 310.0, "Parker Hannifin Corp", 18, 7.6, 0.22),
        ("SP006", "Proportional Hydraulic Valve", "Hydraulics", "M004", 2, 4, 1120.0, "Bosch Rexroth AG", 26, 3.3, 0.15),
        ("SP007", "Press Overload Relief Cartridge", "Hydraulics", "M005", 5, 4, 420.0, "Bosch Rexroth AG", 19, 3.1, 0.14),
        ("SP008", "Heater Band & Thermocouple Set", "Thermal", "M006", 7, 5, 165.0, "Omega Thermal Supply", 10, 4.8, 0.15),
        ("SP009", "Rotary Screw Intake Valve Kit", "Pneumatics", "M007", 2, 5, 640.0, "Atlas Copco Parts", 21, 5.8, 0.20),
        ("SP010", "Compressor Oil Separator Element", "Filters", "M007", 3, 6, 215.0, "Atlas Copco Parts", 12, 8.4, 0.16),
        ("SP011", "Backup Compressor Air Filter", "Filters", "M008", 12, 6, 95.0, "Atlas Copco Parts", 9, 3.0, 0.10),
        ("SP012", "Welding Torch Contact Tip Pack", "Consumables", "M009", 18, 12, 68.0, "Lincoln Electric Pro", 7, 11.5, 0.14),
        ("SP013", "Wire Feed Drive Roll Assembly", "Mechanical", "M010", 3, 5, 290.0, "Lincoln Electric Pro", 16, 4.7, 0.18),
        ("SP014", "Weld Inverter IGBT Power Board", "Electronics", "M010", 1, 2, 1450.0, "Fanuc Motion Systems", 28, 1.9, 0.12),
        ("SP015", "Conveyor Gearbox Tapered Bearing", "Bearings", "M011", 4, 5, 340.0, "SKF Precision Industrial", 20, 4.6, 0.16),
        ("SP016", "VFD Motor Controller 15kW", "Electronics", "M012", 1, 3, 980.0, "Siemens Drive Tech", 25, 2.8, 0.15),
        ("SP017", "Transfer Chain Tensioner Sprocket", "Mechanical", "M012", 3, 4, 230.0, "THK Linear Tech", 15, 4.2, 0.14),
        ("SP018", "Chiller Glycol Circulator Gasket", "Seals & Gaskets", "M013", 38, 8, 85.0, "Parker Hannifin Corp", 10, 2.2, 0.08),
        ("SP019", "Refrigerant Expansion Valve", "Thermal", "M013", 5, 4, 390.0, "Omega Thermal Supply", 14, 2.0, 0.10),
        ("SP020", "Mold Chiller Flow Switch", "Electronics", "M014", 6, 3, 195.0, "Siemens Drive Tech", 12, 1.5, 0.08),
        ("SP021", "Vacuum Suction Cup & Manifold", "Pneumatics", "M015", 10, 8, 110.0, "Parker Hannifin Corp", 9, 6.2, 0.12),
        ("SP022", "Case Packer Timing Belt", "Mechanical", "M015", 42, 6, 130.0, "THK Linear Tech", 11, 1.8, 0.06),
        ("SP023", "Turntable Optical Proximity Sensor", "Electronics", "M016", 9, 4, 125.0, "Siemens Drive Tech", 10, 1.4, 0.08),
        ("SP024", "CNC Tool Changer Gripper Finger", "Mechanical", "M003", 5, 4, 275.0, "SKF Precision Industrial", 16, 3.2, 0.12),
    ]

    # 4. Production Schedules: 30 historical months (2024-07 .. 2026-12) + 6 forecast months (2027-01 .. 2027-06)
    all_months = _month_starts((2024, 7), 36)
    hist_months = all_months[:30]
    future_months = all_months[30:]

    prod_rows = []
    for idx, m_dt in enumerate(all_months):
        month_num = m_dt.month
        # Realistic manufacturing seasonality: Q3/Q4 surge (Sep-Nov), Jan dip
        seasonal = 1.0 + 0.18 * np.sin(2 * np.pi * (month_num - 7) / 12.0)
        # Gradual capacity expansion trend (+0.4% per month)
        growth = 1.0 + 0.004 * idx
        util = float(np.clip(78.0 * seasonal * (1.0 + 0.002 * idx) + rng.normal(0, 2.2), 62.0, 97.5))
        shifts = 3 if util >= 82.0 else 2
        planned_units = int(round(12000 * (util / 80.0) * growth))
        pm_events = int(4 + (1 if month_num in (3, 6, 9, 12) else 0) + rng.integers(0, 3))
        prod_rows.append({
            "month": m_dt.strftime("%Y-%m"),
            "plant_utilization_pct": round(util, 1),
            "shift_count": shifts,
            "planned_output_units": planned_units,
            "seasonal_index": round(float(seasonal), 3),
            "scheduled_pm_events": pm_events,
            "is_forecast_horizon": 1 if m_dt >= future_months[0] else 0,
            "is_synthetic": 1,
        })
    prod_df = pd.DataFrame(prod_rows)
    prod_lookup = {r["month"]: r for r in prod_rows}

    # 5. Historical Spare Parts Demand (30 months x 24 parts = 720 records) + Work Orders
    demand_rows: List[dict] = []
    wo_rows: List[dict] = []
    machine_map = machines_df.set_index("machine_id").to_dict("index")

    wo_counter = 1001
    failure_modes_by_type = {
        "CNC Machining Center": ["Spindle bearing wear", "Servo drive fault", "Coolant seal leak"],
        "Hydraulic Press": ["Main ram seal blowout", "Hydraulic pressure drop", "Valve spool sticking"],
        "Injection Molder": ["Heater band burnout", "Thermocouple drift"],
        "Industrial Compressor": ["Intake valve fatigue", "Oil separator clogging"],
        "Robotic Welder": ["Wire feed slippage", "IGBT thermal overload"],
        "Conveyor Drive": ["Gearbox bearing pitting", "VFD overcurrent trip"],
        "Industrial Chiller": ["Expansion valve fouling", "Flow switch fault"],
        "Packaging Line": ["Vacuum cup tear", "Proximity sensor misalignment"],
    }

    part_avg_hist = {}
    for (
        p_id, p_name, p_cat, m_id, stock_qty, min_stock, unit_price,
        supplier, lead_days, base_monthly_demand, trend_slope
    ) in part_specs:
        m_info = machine_map[m_id]
        m_type = m_info["machine_type"]
        crit = m_info["criticality"]
        part_consumptions = []

        for m_idx, m_dt in enumerate(hist_months):
            ym = m_dt.strftime("%Y-%m")
            p_sched = prod_lookup[ym]
            util_ratio = p_sched["plant_utilization_pct"] / 80.0
            seasonal_idx = p_sched["seasonal_index"]

            # Machine operating hours in month scale with utilization & shifts
            op_hrs_month = round(float(390.0 * util_ratio + rng.normal(0, 18.0)), 1)
            # Breakdown likelihood rises slightly with machine age/previous failures
            fail_prob = 0.08 + 0.04 * m_info["previous_failures"] + (0.08 if util_ratio > 1.05 else 0.0)
            breakdowns = int(rng.poisson(fail_prob))
            pm_count = 1 if (m_idx % 3 == 0) else 0

            # Authentic structured demand equation
            growth_factor = 1.0 + trend_slope * (m_idx / 12.0)
            expected_qty = (
                base_monthly_demand
                * (0.55 * util_ratio + 0.45 * seasonal_idx)
                * growth_factor
                + breakdowns * max(1.0, base_monthly_demand * 0.35)
                + pm_count * max(0.5, base_monthly_demand * 0.20)
            )
            qty = int(max(0, round(expected_qty + rng.normal(0, max(0.5, base_monthly_demand * 0.14)))))
            part_consumptions.append(qty)

            # Simulate actual vendor lead time (with occasional supplier delays)
            delay_spike = int(rng.choice([0, 0, 0, 3, 6, 9]))
            actual_lt = int(max(3, round(lead_days + rng.normal(0, lead_days * 0.12) + delay_spike)))

            demand_rows.append({
                "month": ym,
                "part_id": p_id,
                "part_name": p_name,
                "machine_id": m_id,
                "machine_criticality": crit,
                "quantity_consumed": qty,
                "operating_hours_month": op_hrs_month,
                "breakdown_count": breakdowns,
                "pm_count": pm_count,
                "plant_utilization_pct": p_sched["plant_utilization_pct"],
                "seasonal_index": seasonal_idx,
                "vendor_lead_time_days": lead_days,
                "actual_delivery_days": actual_lt,
                "is_synthetic": 1,
            })

            # Create corresponding maintenance work orders when breakdowns or PMs occur
            if breakdowns > 0 or pm_count > 0:
                is_bd = breakdowns > 0
                wo_type = "Breakdown" if is_bd else "Preventive"
                f_mode = str(rng.choice(failure_modes_by_type.get(m_type, ["Wear & tear"]))) if is_bd else "Scheduled Preventive PM"
                dt_hrs = round(float(rng.uniform(3.5, 11.5) if is_bd else rng.uniform(1.0, 2.8)), 1)
                labor_hrs = round(dt_hrs * float(rng.uniform(1.1, 1.5)), 1)
                wo_date = (m_dt + timedelta(days=int(rng.integers(1, 27)))).isoformat()
                wo_rows.append({
                    "work_order_id": f"WO-{wo_counter}",
                    "created_date": wo_date,
                    "machine_id": m_id,
                    "part_id": p_id,
                    "order_type": wo_type,
                    "failure_mode": f_mode,
                    "parts_used": max(1, min(qty, int(round(max(1, qty * 0.45))))),
                    "downtime_hours": dt_hrs,
                    "labor_hours": labor_hrs,
                    "status": "Completed",
                    "is_synthetic": 1,
                })
                wo_counter += 1

        part_avg_hist[p_id] = round(float(np.mean(part_consumptions)), 2)

    # Add open / pending work orders for realistic active backlog on the dashboard
    pending_wos = [
        ("WO-9001", "2026-12-12", "M001", "SP001", "Breakdown", "Spindle bearing vibration spike", 2, 0.0, 8.0, "Open"),
        ("WO-9002", "2026-12-13", "M004", "SP005", "Breakdown", "Hydraulic ram pressure drop & seal seep", 2, 0.0, 7.0, "Open"),
        ("WO-9003", "2026-12-13", "M007", "SP009", "Preventive", "Compressor intake valve overhaul", 1, 0.0, 6.5, "Scheduled"),
        ("WO-9004", "2026-12-14", "M012", "SP016", "Preventive", "VFD thermal inspection & replacement", 1, 0.0, 4.5, "Open"),
        ("WO-9005", "2026-12-14", "M002", "SP003", "Preventive", "Coolant pump mechanical seal PM", 1, 0.0, 4.0, "Scheduled"),
        ("WO-9006", "2026-12-14", "M010", "SP013", "Preventive", "Wire feed drive roll replacement", 1, 0.0, 3.5, "Scheduled"),
    ]
    for wo in pending_wos:
        wo_rows.append({
            "work_order_id": wo[0],
            "created_date": wo[1],
            "machine_id": wo[2],
            "part_id": wo[3],
            "order_type": wo[4],
            "failure_mode": wo[5],
            "parts_used": wo[6],
            "downtime_hours": wo[7],
            "labor_hours": wo[8],
            "status": wo[9],
            "is_synthetic": 1,
        })

    # Build Spare Parts DataFrame
    parts_rows = []
    for (
        p_id, p_name, p_cat, m_id, stock_qty, min_stock, unit_price,
        supplier, lead_days, _, _
    ) in part_specs:
        parts_rows.append({
            "part_id": p_id,
            "part_name": p_name,
            "category": p_cat,
            "machine_id": m_id,
            "available_quantity": stock_qty,
            "min_stock_level": min_stock,
            "historical_avg_monthly": part_avg_hist[p_id],
            "unit_price": unit_price,
            "supplier_name": supplier,
            "vendor_lead_time_days": lead_days,
            "is_synthetic": 1,
        })

    spare_parts_df = pd.DataFrame(parts_rows)
    demand_df = pd.DataFrame(demand_rows)
    work_orders_df = pd.DataFrame(wo_rows)

    datasets = {
        "machines": machines_df,
        "spare_parts": spare_parts_df,
        "historical_demand": demand_df,
        "work_orders": work_orders_df,
        "sensor_readings": sensor_df,
        "production_schedules": prod_df,
    }

    if save_csv:
        output_dir.mkdir(parents=True, exist_ok=True)
        for name, df in datasets.items():
            df.to_csv(output_dir / f"{name}.csv", index=False)

    return datasets


if __name__ == "__main__":
    data = generate_all_synthetic_data()
    for k, v in data.items():
        print(f"{k}: {len(v)} rows, {len(v.columns)} cols")
