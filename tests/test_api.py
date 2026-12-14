"""FastAPI REST API integration, validation, and SPA serving tests."""

from __future__ import annotations

import io

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.main import create_app


@pytest.fixture(scope="module")
def api_client(tmp_path_factory):
    tmp_dir = tmp_path_factory.mktemp("api_test_db")
    app = create_app(db_path=tmp_dir / "api_test.db")
    with TestClient(app) as client:
        yield client


def test_health_and_dashboard(api_client: TestClient):
    h = api_client.get("/api/health")
    assert h.status_code == 200
    h_json = h.json()
    assert h_json["status"] == "ok"
    assert h_json["table_counts"]["machines"] == 16

    d = api_client.get("/api/dashboard")
    assert d.status_code == 200
    d_json = d.json()
    assert d_json["kpis"]["registered_machines"] == 16
    assert d_json["kpis"]["registered_spare_parts"] == 24
    assert len(d_json["top_parts_comparison"]) == 10
    assert len(d_json["plant_demand_trend"]) == 36


def test_machines_telemetry_and_mutations(api_client: TestClient):
    r = api_client.get("/api/machines")
    assert r.status_code == 200
    assert len(r.json()["machines"]) == 16

    tel = api_client.get("/api/machines/M001/telemetry")
    assert tel.status_code == 200
    assert len(tel.json()["telemetry"]) == 90

    missing = api_client.get("/api/machines/M999/telemetry")
    assert missing.status_code == 404

    # Register new machine & log sensor telemetry
    up = api_client.post("/api/machines", json={
        "machine_id": "M099",
        "machine_name": "Test CNC Cell",
        "machine_type": "CNC Machining Center",
        "production_line": "Line A - Precision Machining",
        "criticality": "High",
        "downtime_cost_per_hr": 4000,
        "operating_hours": 1500,
        "previous_failures": 0,
    })
    assert up.status_code == 200

    sens = api_client.post("/api/machines/M099/sensors", json={
        "temperature_c": 65.5,
        "vibration_mms": 2.9,
        "pressure_bar": 6.4,
        "operating_hours": 1512,
    })
    assert sens.status_code == 200

    # Validation check: negative temperature rejected (422)
    bad_sens = api_client.post("/api/machines/M099/sensors", json={
        "temperature_c": -10,
        "vibration_mms": 2.9,
        "pressure_bar": 6.4,
        "operating_hours": 1512,
    })
    assert bad_sens.status_code == 422


def test_inventory_and_reorder_decisions(api_client: TestClient):
    inv = api_client.get("/api/inventory")
    assert inv.status_code == 200
    assert len(inv.json()["parts"]) >= 24

    adj = api_client.post("/api/inventory/parts/SP001/adjust", json={
        "transaction_type": "receive",
        "quantity": 5,
        "reason": "Test stock receipt",
    })
    assert adj.status_code == 200
    assert adj.json()["available_quantity"] == 7

    dec = api_client.post("/api/reorder-plan/SP001/decision", json={
        "decision": "Modified",
        "approved_qty": 12,
        "notes": "Expedite order",
    })
    assert dec.status_code == 200
    assert dec.json()["approved_qty"] == 12

    plan = api_client.get("/api/reorder-plan")
    assert plan.status_code == 200
    sp1 = [p for p in plan.json()["reorder_plan"] if p["part_id"] == "SP001"][0]
    assert sp1["manager_decision"] == "Modified"
    assert sp1["approved_qty"] == 12


def test_forecasting_maintenance_and_priorities(api_client: TestClient):
    fc = api_client.get("/api/forecasting")
    assert fc.status_code == 200
    assert len(fc.json()["model_comparison"]) == 4

    fc1 = api_client.get("/api/forecasting/SP001")
    assert fc1.status_code == 200
    assert len(fc1.json()["trajectory"]) == 36
    assert "what_predicted" in fc1.json()["explanation"]

    pm = api_client.get("/api/maintenance")
    assert pm.status_code == 200
    assert len(pm.json()["model_comparison"]) == 3

    pm1 = api_client.get("/api/maintenance/M001")
    assert pm1.status_code == 200
    assert pm1.json()["explanation"]["risk_level"] in ("High", "Critical")

    prio = api_client.get("/api/priorities?weekly_tech_hours=20")
    assert prio.status_code == 200
    allocs = [r["resource_allocation"] for r in prio.json()["priorities"]]
    assert "Deferred (Tech Capacity Limit)" in allocs


def test_what_if_assistant_csv_and_reports(api_client: TestClient):
    sim = api_client.post("/api/what-if", json={
        "supplier_delay_days": 14,
        "demand_change_pct": 25,
        "forced_failed_machines": ["M003"],
        "inventory_shock_pct": -20,
        "weekly_tech_hours": 80,
    })
    assert sim.status_code == 200
    assert sim.json()["delta_summary"]["simulated_emergency_parts"] >= sim.json()["delta_summary"]["baseline_emergency_parts"]

    chat = api_client.post("/api/assistant", json={"question": "Why is M001 marked critical?"})
    assert chat.status_code == 200
    assert "M001" in chat.json()["answer"]

    # CSV template & invalid CSV upload check
    tmpl = api_client.get("/api/data/template/machines")
    assert tmpl.status_code == 200
    assert "machine_id" in tmpl.text

    bad_csv = api_client.post(
        "/api/data/upload/machines",
        files={"file": ("bad.csv", b"col1,col2\n1,2\n", "text/csv")},
    )
    assert bad_csv.status_code == 400

    # Reports & CSV exports
    rep = api_client.get("/api/reports/executive")
    assert rep.status_code == 200
    assert "AegisPlant AI" in rep.json()["markdown"]

    exp = api_client.get("/api/reports/export/priorities")
    assert exp.status_code == 200
    assert "priority_rank" in exp.text

    # Reset restores 16 synthetic machines
    rst = api_client.post("/api/data/reset-synthetic")
    assert rst.status_code == 200
    assert rst.json()["counts"]["machines"] == 16


def test_spa_single_url_serving(api_client: TestClient):
    root = api_client.get("/")
    assert root.status_code == 200
    assert '<div id="root"></div>' in root.text

    # React client-side page refresh routes should also return index.html
    for route in ("/dashboard", "/machines", "/forecasting", "/maintenance", "/whatif"):
        res = api_client.get(route)
        assert res.status_code == 200
        assert '<div id="root"></div>' in res.text

    # Path traversal must never leak backend/src files
    traversal = api_client.get("/../src/config.py")
    assert "CRITICALITY_WEIGHTS" not in traversal.text

    bad_api = api_client.get("/api/nonexistent")
    assert bad_api.status_code == 404

