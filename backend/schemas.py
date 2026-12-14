"""Pydantic v2 request and response validation schemas for AegisPlant AI REST API."""

from __future__ import annotations

from typing import List, Literal, Optional

from pydantic import BaseModel, Field


class MachineUpsertRequest(BaseModel):
    machine_id: str = Field(..., min_length=2, max_length=20)
    machine_name: str = Field(..., min_length=2, max_length=120)
    machine_type: str = Field(..., min_length=2, max_length=80)
    production_line: str = Field(..., min_length=2, max_length=80)
    criticality: Literal["Critical", "High", "Medium", "Low"]
    downtime_cost_per_hr: float = Field(..., gt=0)
    installation_date: str = Field(default="2024-01-15")
    operating_hours: float = Field(..., ge=0)
    previous_failures: int = Field(default=0, ge=0)
    est_repair_hours: float = Field(default=4.0, gt=0, le=100)


class SensorReadingRequest(BaseModel):
    temperature_c: float = Field(..., ge=0.0, le=250.0)
    vibration_mms: float = Field(..., ge=0.0, le=50.0)
    pressure_bar: float = Field(..., ge=0.0, le=500.0)
    operating_hours: float = Field(..., ge=0.0)


class SparePartUpsertRequest(BaseModel):
    part_id: str = Field(..., min_length=2, max_length=20)
    part_name: str = Field(..., min_length=2, max_length=120)
    category: str = Field(..., min_length=2, max_length=60)
    machine_id: str = Field(..., min_length=2, max_length=20)
    available_quantity: int = Field(..., ge=0)
    min_stock_level: int = Field(..., ge=1)
    unit_price: float = Field(..., gt=0)
    supplier_name: str = Field(..., min_length=2, max_length=100)
    vendor_lead_time_days: int = Field(..., ge=1, le=180)


class StockAdjustRequest(BaseModel):
    transaction_type: Literal["consume", "receive"]
    quantity: int = Field(..., ge=1, le=10000)
    reason: str = Field(default="Manual inventory transaction", max_length=200)


class ReorderDecisionRequest(BaseModel):
    decision: Literal["Accepted", "Modified", "Rejected"]
    approved_qty: Optional[int] = Field(default=None, ge=0)
    notes: str = Field(default="", max_length=300)


class WhatIfRequest(BaseModel):
    supplier_delay_days: int = Field(default=0, ge=0, le=60)
    demand_change_pct: float = Field(default=0.0, ge=-50.0, le=150.0)
    forced_failed_machines: List[str] = Field(default_factory=list)
    inventory_shock_pct: float = Field(default=0.0, ge=-90.0, le=100.0)
    weekly_tech_hours: float = Field(default=160.0, ge=10.0, le=400.0)


class AssistantQueryRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=500)
