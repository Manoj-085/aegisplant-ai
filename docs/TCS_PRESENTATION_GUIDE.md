# AegisPlant AI — TCS Industry Challenge Presentation & Architecture Guide

## 1. Project Overview
**AegisPlant AI** (*AI-Based Spare Parts Demand and Maintenance Prioritization Planner*) is an enterprise decision-support platform for manufacturing plants. It unifies equipment sensor telemetry, maintenance work order history, spare parts consumption, production schedules, vendor lead times, and asset criticality into an explainable AI planning system.

---

## 2. Problem Identification
Manufacturing operations face severe compounding losses from disconnected maintenance and inventory planning:
1. **Unplanned Production Stoppages**: Critical spare parts are out of stock when high-value machines fail.
2. **Excess Working Capital & Carrying Costs**: Reactive over-ordering of slow-moving parts inflates storage and obsolescence costs.
3. **Flawed Static Averages**: Historical averages fail when production schedules surge, seasons shift, or machines age.
4. **Vendor Lead-Time Blindness**: Reorders placed without lead-time buffer cause weeks of delayed repairs and +40% emergency air-freight surcharges.
5. **Unstructured Maintenance Queues**: Technicians lack an auditable, risk-and-impact-weighted priority list when labor hours are constrained.

---

## 3. Proposed Solution
AegisPlant AI replaces gut-feel spreadsheets with a closed-loop intelligence pipeline:
- **Forecasts spare parts demand** across a 6-month horizon using out-of-time validated ML & time-series models.
- **Predicts 14-day machine failure risk** using calibrated classifiers over thermal, vibration, pressure, and failure-history features.
- **Prioritizes maintenance jobs** via an auditable 0–100 multi-factor score factoring in parts readiness and weekly technician hours.
- **Optimizes spare parts reorders** with criticality-weighted Safety Stock, Reorder Points, shortage dates, and quantified financial savings.
- **Explains every decision** (5-question XAI framework) and supports real-time **What-If stress-testing** and **Natural-Language Q&A**.

---

## 4. System Architecture Diagram
```mermaid
flowchart TB
    UI["Streamlit Enterprise UI (app.py + ui_helpers.py)"]
    DB[("SQLite Database (aegisplant.db)\nMachines, Parts, Demand, WOs, Sensors, Schedules, Decisions")]
    GEN["Synthetic Generator & CSV Importer\n(src/data/synthetic_generator.py)"]
    PREP["Leakage-Free Preprocessing\n(src/data/preprocessing.py)"]
    DF["AI Demand Forecaster\nRidge / RF / GBR / Holt-Winters\n(src/ml/demand_forecaster.py)"]
    PM["Predictive Maintenance Classifier\nCalibrated LR / RF / GBR\n(src/ml/predictive_maintenance.py)"]
    PRIO["Maintenance Prioritizer\n0-100 Score + Tech Capacity\n(src/engine/prioritizer.py)"]
    INV["Inventory & Cost Optimizer\nSafety Stock, ROP, PO Workflow\n(src/engine/inventory_optimizer.py)"]
    WIF["What-If Simulator & AI Assistant\n(what_if.py + assistant.py)"]
    REP["Executive Report Generator\n(src/reports/report_generator.py)"]

    GEN --> DB
    DB --> PREP
    PREP --> DF
    PREP --> PM
    DF --> INV
    PM --> PRIO
    INV --> PRIO
    DB --> PRIO
    DB --> INV
    DF --> WIF
    PM --> WIF
    PRIO --> UI
    INV --> UI
    WIF --> UI
    REP --> UI
    UI -->|CRUD, Stock Updates, Approvals, CSV Upload| DB
```

---

## 5. Data Flow Diagram
```mermaid
flowchart LR
    S["Equipment Sensors + Work Orders"] --> F1["Causal 7d Slopes & Nominal Deviations"]
    H["Monthly Consumption + Production Schedules"] --> F2["Causal Lag 1/2/3 & Rolling 3M/6M Windows"]
    F1 --> M1["Calibrated PM Classifier -> Failure Prob & XAI"]
    F2 --> M2["Multi-Model Forecaster -> 6M Demand & XAI"]
    M1 --> D1["Priority Engine (0-100) + Crew Scheduling"]
    M2 --> D2["Safety Stock, ROP & Shortage Dates"]
    V["Vendor Lead Times + Unit Prices"] --> D2
    D2 --> D1
    D1 --> OUT["Manager Actions, What-If Stress Tests & Cost Reports"]
    D2 --> OUT
```

---

## 6. AI/ML Methodology
1. **Strict Anti-Leakage Design**:
   - Demand features (`lag_1..3`, `rolling_mean_3/6`, `rolling_std_3`) use shifted windows (`t-1` and earlier).
   - Demand models are evaluated strictly on an out-of-time 6-month validation block (no random shuffling).
   - Predictive maintenance uses causal 7-day rolling averages/slopes and an out-of-time chronological split.
2. **Automated Model Selection**:
   - Demand Forecasting benchmarks `Linear Regression (Ridge)`, `Random Forest Regressor`, `Gradient Boosting Regressor`, and `Holt-Winters Time-Series` using `MAE`, `RMSE`, and `R²`, selecting the lowest-RMSE model.
   - Predictive Maintenance benchmarks calibrated `Logistic Regression`, `Random Forest`, and `Gradient Boosting` using `Accuracy`, `Precision`, `Recall`, `F1-Score`, `ROC-AUC`, and Confusion Matrix.
3. **Explainable AI (XAI)**:
   - Global permutation importance on held-out validation splits.
   - Local feature attribution per machine and per spare part measuring signed marginal shifts vs healthy/fleet median baselines, answering: *What*, *Why*, *Influencing Data*, *Action*, and *Consequence if Ignored*.

---

## 7. Model Evaluation Summary
Validation results are dynamically computed and displayed inside modules **4. AI Demand Forecasting** and **5. Predictive Maintenance**, including full metric tables, confusion matrices, and residual confidence intervals.

---

## 8. Business Impact Analysis
- **Prevents Unplanned Downtime**: Early detection on critical assets (e.g., `M001` CNC Spindle, `M004` Hydraulic Press) paired with pre-positioned parts avoids multi-thousand-dollar/hour line stoppages.
- **Eliminates Emergency Expediting**: Lead-time-buffered Reorder Points avoid the +40% rush procurement surcharge.
- **Cuts Carrying Costs**: Identifies overstocked slow-moving SKUs (`SP018`, `SP022`) to free working capital (22% annual carrying cost savings).

---

## 9. Innovation & Unique Features
1. **Closed-Loop Convergence**: Connects ML failure risk directly to spare parts readiness inside the maintenance priority score.
2. **Zero Black-Box Priorities**: Every priority score and reorder quantity is mathematically decomposed and explained in plain business terms.
3. **Interactive What-If Digital Twin**: Stress-tests vendor delays, demand spikes, sudden breakdowns, and technician shortages on live ML pipelines.
4. **Grounded AI Planning Assistant**: Natural-language Q&A strictly anchored in live database and model results.

---

## 10. Limitations & Future Improvements
- **Limitations**: Default dataset is synthetic (`is_synthetic=1`) until production ERP/CMMS CSVs are uploaded; single-echelon warehouse model; rule-assisted NLP router rather than external LLM API (chosen intentionally for zero-hallucination deterministic grounding and offline reliability).
- **Future Improvements**: Multi-plant warehouse transfer optimization, direct SAP/Maximo REST connectors, survival analysis (Weibull RUL curves), and LLM synthesis layer with strict RAG citation checks.

---

## 11. Panel Demonstration Scenario (5-Minute Walkthrough)
1. **Executive Dashboard**: Highlight active Critical Alerts (`M001`, `M004`) and Emergency Shortages (`SP001`, `SP005`).
2. **Predictive Maintenance**: Inspect `M001` — show calibrated failure probability, vibration/temperature drift, and XAI attribution.
3. **Demand Forecasting**: Inspect `SP001` — show 6-month forecast rising with production schedule utilization and validation benchmark.
4. **Maintenance Prioritization**: Reduce weekly technician hours from 160 to 80 to demonstrate dynamic crew-constrained scheduling and parts bottleneck flagging.
5. **Reorder & Cost Optimizer**: Approve/Modify `SP001` PO, verify SQLite persistence, and show annual cost benefit breakdown.
6. **What-If & AI Assistant**: Run `+14 day` supplier delay + `+20%` demand surge simulation, then query `"Why is M001 marked critical?"` and `"How can inventory carrying costs be reduced?"`.
7. **Reports**: Export `AegisPlant_Executive_Report.md`.
