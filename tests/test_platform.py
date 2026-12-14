"""Comprehensive integration and unit test suite for AegisPlant AI."""

from __future__ import annotations

import pandas as pd
import pytest

from src.config import DB_PATH, get_config_value
from src.data.database import DatabaseManager
from src.data.preprocessing import build_demand_features, build_pm_features
from src.data.synthetic_generator import generate_all_synthetic_data
from src.engine.assistant import answer_planning_question
from src.engine.inventory_optimizer import optimize_inventory_and_costs
from src.engine.prioritizer import compute_maintenance_priorities
from src.engine.what_if import run_what_if_simulation
from src.ml.demand_forecaster import train_and_forecast_demand
from src.ml.predictive_maintenance import train_and_predict_maintenance
from src.reports.report_generator import generate_executive_markdown_report


@pytest.fixture(scope="module")
def pipeline_context(tmp_path_factory):
    tmp_dir = tmp_path_factory.mktemp("aegis_test_db")
    db = DatabaseManager(db_path=tmp_dir / "test_aegis.db")
    db.seed_synthetic_data(force=True, seed=42)
    data = db.load_all()

    demand_bundle = train_and_forecast_demand(
        data["historical_demand"], data["spare_parts"], data["production_schedules"]
    )
    pm_bundle = train_and_predict_maintenance(
        data["sensor_readings"], data["machines"]
    )
    inv_bundle = optimize_inventory_and_costs(
        spare_parts=data["spare_parts"],
        machines=data["machines"],
        next_month_forecasts=demand_bundle.next_month_forecasts,
        historical_demand=data["historical_demand"],
        reorder_decisions=data["reorder_decisions"],
        forecast_rmse=demand_bundle.best_metrics["RMSE"],
    )
    priorities = compute_maintenance_priorities(
        machine_predictions=pm_bundle.machine_predictions,
        spare_parts=data["spare_parts"],
        work_orders=data["work_orders"],
    )
    return {
        "db": db,
        "data": data,
        "demand": demand_bundle,
        "pm": pm_bundle,
        "inv": inv_bundle,
        "priorities": priorities,
    }


def test_synthetic_data_and_db_seeding(pipeline_context):
    data = pipeline_context["data"]
    assert len(data["machines"]) == 16
    assert len(data["spare_parts"]) == 24
    assert len(data["historical_demand"]) == 720
    assert len(data["sensor_readings"]) == 16 * 365
    assert (data["machines"]["is_synthetic"] == 1).all()
    assert pipeline_context["db"].has_synthetic_data() is True


def test_demand_features_no_leakage(pipeline_context):
    data = pipeline_context["data"]
    feat = build_demand_features(data["historical_demand"], data["production_schedules"])
    # Check lag_1 equals previous month quantity for SP001
    sp1 = feat[feat["part_id"] == "SP001"].sort_values("month_dt")
    raw_sp1 = data["historical_demand"][data["historical_demand"]["part_id"] == "SP001"].sort_values("month")
    assert sp1.iloc[0]["lag_1"] == raw_sp1.iloc[2]["quantity_consumed"]


def test_demand_forecast_models_and_xai(pipeline_context):
    demand = pipeline_context["demand"]
    assert len(demand.model_comparison) == 4
    assert demand.best_metrics["MAE"] >= 0
    assert demand.best_metrics["RMSE"] >= demand.best_metrics["MAE"] - 1e-6
    assert len(demand.next_month_forecasts) == 24
    assert len(demand.future_trajectory) == 24 * 6
    exp = demand.part_explanations["SP001"]
    assert "what_predicted" in exp and "consequence_if_ignored" in exp
    assert len(exp["influencing_data"]) >= 1


def test_predictive_maintenance_calibration_and_high_risk(pipeline_context):
    pm = pipeline_context["pm"]
    assert len(pm.model_comparison) == 3
    assert 0.0 <= pm.best_metrics["ROC_AUC"] <= 1.0
    assert pm.confusion_matrix_arr.shape == (2, 2)
    m001 = pm.machine_predictions[pm.machine_predictions["machine_id"] == "M001"].iloc[0]
    assert m001["risk_level"] in ("High", "Critical")
    assert m001["failure_prob_pct"] >= 45.0


def test_maintenance_prioritization_transparency_and_capacity(pipeline_context):
    prio_full = pipeline_context["priorities"]
    assert len(prio_full) == 16
    # Verify exact sum of components matches priority_score (within rounding)
    row0 = prio_full.iloc[0]
    comp_sum = row0["pts_failure"] + row0["pts_impact"] + row0["pts_urgency"] + row0["pts_parts"] + row0["pts_backlog"]
    assert abs(comp_sum - row0["priority_score"]) <= 0.3

    # Constrained technician capacity triggers deferred tasks
    prio_tight = compute_maintenance_priorities(
        pipeline_context["pm"].machine_predictions,
        pipeline_context["data"]["spare_parts"],
        pipeline_context["data"]["work_orders"],
        weekly_tech_hours=12.0,
    )
    assert (prio_tight["resource_allocation"] == "Deferred (Tech Capacity Limit)").any()


def test_inventory_shortages_and_cost_optimization(pipeline_context):
    inv = pipeline_context["inv"]
    plan = inv.reorder_plan
    assert inv.cost_summary["current_inventory_value"] > 0
    assert inv.cost_summary["annual_carrying_savings"] > 0
    # SP001 & SP005 were seeded with critical shortage
    sp1 = plan[plan["part_id"] == "SP001"].iloc[0]
    assert bool(sp1["emergency_warning"]) is True
    assert sp1["recommended_reorder_qty"] > 0


def test_what_if_simulation_increases_shortages_on_delay_and_surge(pipeline_context):
    sim = run_what_if_simulation(
        data=pipeline_context["data"],
        baseline_priorities=pipeline_context["priorities"],
        baseline_inventory=pipeline_context["inv"],
        supplier_delay_days=20,
        demand_change_pct=40.0,
        forced_failed_machines=["M003"],
        inventory_shock_pct=-30.0,
        weekly_tech_hours=40.0,
    )
    assert sim.delta_summary["simulated_emergency_parts"] >= sim.delta_summary["baseline_emergency_parts"]
    m003_sim = sim.pm_bundle.machine_predictions[sim.pm_bundle.machine_predictions["machine_id"] == "M003"].iloc[0]
    assert m003_sim["risk_level"] == "Critical"


def test_ai_assistant_grounded_responses(pipeline_context):
    ans_m1 = answer_planning_question(
        "Why is M001 marked critical?",
        pipeline_context["priorities"],
        pipeline_context["pm"],
        pipeline_context["demand"],
        pipeline_context["inv"],
    )
    assert "M001" in ans_m1 and "SP001" in ans_m1

    ans_cost = answer_planning_question(
        "How can inventory carrying costs be reduced?",
        pipeline_context["priorities"],
        pipeline_context["pm"],
        pipeline_context["demand"],
        pipeline_context["inv"],
    )
    assert "Carrying Cost" in ans_cost


def test_db_mutations_and_csv_ingestion(tmp_path):
    db = DatabaseManager(db_path=tmp_path / "mut.db")
    db.seed_synthetic_data(force=True)

    # Stock adjustment & reorder approval persistence
    new_qty = db.adjust_part_stock("SP001", 10, "Emergency receipt")
    assert new_qty == 12
    db.save_reorder_decision("SP001", "Accepted", 8, 8, "Approved")
    dec = db.load_table("reorder_decisions")
    assert dec.loc[dec["part_id"] == "SP001", "decision"].values[0] == "Accepted"

    # CSV upload validation
    bad_df = pd.DataFrame({"wrong_col": [1, 2]})
    ok, msg = db.ingest_uploaded_csv("machines", bad_df)
    assert ok is False

    valid_machines = db.load_table("machines").drop(columns=["is_synthetic"])
    ok2, msg2 = db.ingest_uploaded_csv("machines", valid_machines)
    assert ok2 is True
    assert (db.load_table("machines")["is_synthetic"] == 0).all()


def test_executive_report_generation(pipeline_context):
    md = generate_executive_markdown_report(
        pipeline_context["data"]["machines"],
        pipeline_context["data"]["spare_parts"],
        pipeline_context["priorities"],
        pipeline_context["demand"],
        pipeline_context["pm"],
        pipeline_context["inv"],
    )
    assert "AegisPlant AI" in md
    assert "M001" in md
    assert "SP001" in md


def test_cloud_config_and_secrets_fallback(monkeypatch):
    # Should never crash when secrets.toml does not exist
    assert get_config_value("NON_EXISTENT_AEGIS_KEY", "fallback_val") == "fallback_val"
    monkeypatch.setenv("NON_EXISTENT_AEGIS_KEY", "env_override")
    assert get_config_value("NON_EXISTENT_AEGIS_KEY", "fallback_val") == "env_override"
    assert DB_PATH.is_absolute()

