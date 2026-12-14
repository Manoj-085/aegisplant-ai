import React, { useEffect, useState } from "react";
import { apiGet, apiPost } from "../api";
import KpiCard from "../components/KpiCard";
import StatusBadge from "../components/StatusBadge";

const QUICK_PROMPTS = [
  "Which machines require immediate maintenance?",
  "Which spare parts may run out next month?",
  "Why is M001 marked critical?",
  "What happens if the supplier delivery is delayed?",
  "How can inventory carrying costs be reduced?",
  "What is the ML model evaluation accuracy?",
];

export default function WhatIfAssistantPage({ weeklyTechHours }) {
  const [tab, setTab] = useState("sim");
  const [machines, setMachines] = useState([]);

  // Simulator controls
  const [delayDays, setDelayDays] = useState(7);
  const [demandPct, setDemandPct] = useState(20);
  const [invShockPct, setInvShockPct] = useState(-10);
  const [simTechHours, setSimTechHours] = useState(weeklyTechHours);
  const [forcedMachines, setForcedMachines] = useState([]);
  const [simResult, setSimResult] = useState(null);
  const [simLoading, setSimLoading] = useState(false);

  // Assistant state
  const [question, setQuestion] = useState("");
  const [chatHistory, setChatHistory] = useState([]);
  const [chatLoading, setChatLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    apiGet("/api/machines")
      .then((res) => setMachines(res.machines || []))
      .catch(() => {});
  }, []);

  function toggleForcedMachine(mid) {
    setForcedMachines((prev) =>
      prev.includes(mid) ? prev.filter((x) => x !== mid) : [...prev, mid]
    );
  }

  async function handleRunSimulation() {
    setSimLoading(true);
    setError("");
    try {
      const res = await apiPost("/api/what-if", {
        supplier_delay_days: Number(delayDays),
        demand_change_pct: Number(demandPct),
        forced_failed_machines: forcedMachines,
        inventory_shock_pct: Number(invShockPct),
        weekly_tech_hours: Number(simTechHours),
      });
      setSimResult(res);
    } catch (err) {
      setError(err.message);
    } finally {
      setSimLoading(false);
    }
  }

  async function sendQuestion(text) {
    const q = (text || "").trim();
    if (!q) return;
    setChatLoading(true);
    setError("");
    try {
      const res = await apiPost("/api/assistant", { question: q });
      setChatHistory((prev) => [{ q: res.question, a: res.answer }, ...prev]);
      setQuestion("");
    } catch (err) {
      setError(err.message);
    } finally {
      setChatLoading(false);
    }
  }

  return (
    <div>
      <div className="page-header">
        <h1>What-If Scenario Simulator &amp; AI Planning Assistant</h1>
        <p>Stress-test supply chain &amp; plant shocks or query live AI model outputs in plain English.</p>
      </div>

      {error ? <div className="error-banner">{error}</div> : null}

      <div className="tabs">
        <button className={`tab-btn ${tab === "sim" ? "active" : ""}`} onClick={() => setTab("sim")}>
          What-If Stress-Test Simulator
        </button>
        <button className={`tab-btn ${tab === "chat" ? "active" : ""}`} onClick={() => setTab("chat")}>
          AI Planning Assistant
        </button>
      </div>

      {tab === "sim" ? (
        <div>
          <div className="panel">
            <h3>Scenario Parameters</h3>
            <div className="grid-3">
              <div className="field">
                <label>Supplier Delivery Delay: <strong>+{delayDays} days</strong></label>
                <input type="range" min="0" max="30" value={delayDays} onChange={(e) => setDelayDays(e.target.value)} />
              </div>
              <div className="field">
                <label>Production Demand Change: <strong>{demandPct >= 0 ? `+${demandPct}%` : `${demandPct}%`}</strong></label>
                <input type="range" min="-30" max="60" value={demandPct} onChange={(e) => setDemandPct(e.target.value)} />
              </div>
              <div className="field">
                <label>Inventory Stock Shock: <strong>{invShockPct >= 0 ? `+${invShockPct}%` : `${invShockPct}%`}</strong></label>
                <input type="range" min="-50" max="50" value={invShockPct} onChange={(e) => setInvShockPct(e.target.value)} />
              </div>
            </div>

            <div className="grid-2">
              <div className="field">
                <label>Weekly Technician Hours Available: <strong>{simTechHours} hrs</strong></label>
                <input type="range" min="40" max="240" step="10" value={simTechHours} onChange={(e) => setSimTechHours(e.target.value)} />
              </div>
              <div className="field">
                <label>Inject Sudden Machine Failure(s)</label>
                <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginTop: 4 }}>
                  {machines.map((m) => {
                    const active = forcedMachines.includes(m.machine_id);
                    return (
                      <button
                        type="button"
                        key={m.machine_id}
                        className={`btn ${active ? "" : "btn-outline"}`}
                        style={{ padding: "4px 9px", fontSize: "0.75rem" }}
                        onClick={() => toggleForcedMachine(m.machine_id)}
                      >
                        {m.machine_id}
                      </button>
                    );
                  })}
                </div>
              </div>
            </div>

            <div style={{ marginTop: 14 }}>
              <button className="btn" onClick={handleRunSimulation} disabled={simLoading}>
                {simLoading ? "Running ML Simulation..." : "Run What-If Simulation"}
              </button>
            </div>
          </div>

          {simResult ? (
            <>
              <div className="kpi-grid">
                <KpiCard
                  title="Emergency Shortage Parts"
                  value={simResult.delta_summary.simulated_emergency_parts}
                  subtitle={`Baseline: ${simResult.delta_summary.baseline_emergency_parts} (Δ ${simResult.delta_summary.delta_emergency_parts >= 0 ? "+" : ""}${simResult.delta_summary.delta_emergency_parts})`}
                  variant={simResult.delta_summary.delta_emergency_parts > 0 ? "alert" : "default"}
                />
                <KpiCard
                  title="Critical Priority Machines"
                  value={simResult.delta_summary.simulated_critical_machines}
                  subtitle={`Baseline: ${simResult.delta_summary.baseline_critical_machines} (Δ ${simResult.delta_summary.delta_critical_machines >= 0 ? "+" : ""}${simResult.delta_summary.delta_critical_machines})`}
                  variant={simResult.delta_summary.delta_critical_machines > 0 ? "alert" : "default"}
                />
                <KpiCard
                  title="Deferred Maintenance Tasks"
                  value={simResult.delta_summary.simulated_deferred_tasks}
                  subtitle={`Baseline: ${simResult.delta_summary.baseline_deferred_tasks}`}
                  variant="warn"
                />
                <KpiCard
                  title="Simulated PO Budget"
                  value={`$${Number(simResult.delta_summary.simulated_po_spend).toLocaleString(undefined, { maximumFractionDigits: 0 })}`}
                  subtitle={`Δ vs Baseline: $${Number(simResult.delta_summary.delta_po_spend).toLocaleString(undefined, { maximumFractionDigits: 0 })}`}
                />
              </div>

              <div className="grid-2">
                <div className="panel">
                  <h3>Simulated Priority Ranking Shift</h3>
                  <div className="table-wrap">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th>Rank</th>
                          <th>Machine</th>
                          <th>Band</th>
                          <th>Score</th>
                          <th>Risk %</th>
                          <th>Resource Plan</th>
                        </tr>
                      </thead>
                      <tbody>
                        {simResult.simulated_priorities.map((r) => (
                          <tr key={r.machine_id}>
                            <td>{r.priority_rank}</td>
                            <td><strong>{r.machine_id}</strong> — {r.machine_name}</td>
                            <td><StatusBadge label={r.priority_band} /></td>
                            <td>{r.priority_score}</td>
                            <td>{r.failure_prob_pct}%</td>
                            <td><StatusBadge label={r.resource_allocation} /></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>

                <div className="panel">
                  <h3>Simulated Shortage &amp; Reorder Exposure</h3>
                  <div className="table-wrap">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th>Part</th>
                          <th>Machine</th>
                          <th>Stock</th>
                          <th>Lead</th>
                          <th>Supply</th>
                          <th>Order Qty</th>
                          <th>Shortage Date</th>
                        </tr>
                      </thead>
                      <tbody>
                        {simResult.simulated_emergency_parts.map((r) => (
                          <tr key={r.part_id}>
                            <td><strong>{r.part_id}</strong> — {r.part_name}</td>
                            <td>{r.machine_id}</td>
                            <td>{r.available_quantity}</td>
                            <td>{r.vendor_lead_time_days}d</td>
                            <td>{r.days_of_supply}d</td>
                            <td><strong>{r.recommended_reorder_qty}</strong></td>
                            <td>{r.potential_shortage_date}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              </div>
            </>
          ) : null}
        </div>
      ) : (
        <div className="panel">
          <h3>Grounded Natural-Language AI Planning Assistant</h3>
          <p style={{ color: "#64748b", fontSize: "0.86rem" }}>
            Answers are generated strictly from live SQLite tables, Scikit-learn predictions, and optimizer outputs.
          </p>

          <div style={{ display: "flex", flexWrap: "wrap", gap: 8, marginBottom: 14 }}>
            {QUICK_PROMPTS.map((qp) => (
              <button
                key={qp}
                type="button"
                className="btn btn-outline"
                style={{ fontSize: "0.8rem", padding: "6px 10px" }}
                onClick={() => sendQuestion(qp)}
                disabled={chatLoading}
              >
                {qp}
              </button>
            ))}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendQuestion(question);
            }}
            style={{ display: "flex", gap: 10 }}
          >
            <input
              type="text"
              style={{ flex: 1, padding: "10px 12px", borderRadius: 7, border: "1px solid #cbd5e1" }}
              placeholder="Ask AegisPlant AI about machines, spare parts, risk, or costs..."
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
            />
            <button type="submit" className="btn" disabled={chatLoading}>
              {chatLoading ? "Analyzing..." : "Ask AI"}
            </button>
          </form>

          <div className="chat-box">
            {chatHistory.map((item, idx) => (
              <div key={idx}>
                <div className="chat-msg user">
                  <strong>Manager:</strong> {item.q}
                </div>
                <div className="chat-msg" style={{ marginTop: 6, whiteSpace: "pre-wrap", lineHeight: 1.5 }}>
                  {item.a}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
