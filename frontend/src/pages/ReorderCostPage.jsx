import React, { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiGet, apiPost } from "../api";
import KpiCard from "../components/KpiCard";
import StatusBadge from "../components/StatusBadge";

export default function ReorderCostPage({ refreshTrigger, onDataMutated }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [statusMsg, setStatusMsg] = useState("");

  const [selectedPart, setSelectedPart] = useState("");
  const [decision, setDecision] = useState("Accepted");
  const [approvedQty, setApprovedQty] = useState(0);
  const [notes, setNotes] = useState("Approved per vendor lead time risk");

  useEffect(() => {
    let active = true;
    setLoading(true);
    apiGet("/api/reorder-plan")
      .then((res) => {
        if (!active) return;
        setData(res);
        const actionable = res.reorder_plan.filter((r) => r.recommended_reorder_qty > 0);
        const first = actionable[0] || res.reorder_plan[0];
        if (first && !selectedPart) {
          setSelectedPart(first.part_id);
          setApprovedQty(first.recommended_reorder_qty);
        }
      })
      .catch((err) => active && setError(err.message))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, [refreshTrigger]);

  useEffect(() => {
    if (!data || !selectedPart) return;
    const match = data.reorder_plan.find((p) => p.part_id === selectedPart);
    if (match) {
      setApprovedQty(match.recommended_reorder_qty);
    }
  }, [selectedPart, data]);

  async function handleSaveDecision(e) {
    e.preventDefault();
    if (!selectedPart) return;
    setError("");
    setStatusMsg("");
    try {
      const res = await apiPost(`/api/reorder-plan/${encodeURIComponent(selectedPart)}/decision`, {
        decision,
        approved_qty: Number(approvedQty),
        notes,
      });
      setStatusMsg(res.message);
      onDataMutated();
    } catch (err) {
      setError(err.message);
    }
  }

  if (loading) return <div className="spinner">Computing Reorder Plan &amp; Cost Savings...</div>;
  if (!data) return <div className="error-banner">{error || "Failed to load reorder plan."}</div>;

  const cs = data.cost_summary;
  const asm = data.assumptions;
  const actionable = data.reorder_plan.filter((r) => r.recommended_reorder_qty > 0);
  const selectList = actionable.length > 0 ? actionable : data.reorder_plan;
  const currentPart = data.reorder_plan.find((p) => p.part_id === selectedPart);

  const costBars = [
    { name: "Current Carrying", amount: cs.current_annual_carrying_cost, color: "#1e293b" },
    { name: "Optimized Carrying", amount: cs.recommended_annual_carrying_cost, color: "#16a34a" },
    { name: "Recommended PO", amount: cs.recommended_po_spend, color: "#1d4ed8" },
    {
      name: "Avoided Expedite+DT",
      amount: Number(cs.avoided_emergency_procurement_cost) + Number(cs.estimated_avoided_downtime_cost),
      color: "#0d9488",
    },
  ];

  return (
    <div>
      <div className="page-header">
        <h1>Intelligent Inventory Reorder &amp; Cost Optimization</h1>
        <p>Lead-time-aware Safety Stock, Reorder Points, manager approval workflow, and financial impact quantification.</p>
      </div>

      {error ? <div className="error-banner">{error}</div> : null}
      {statusMsg ? <div className="success-banner">{statusMsg}</div> : null}

      <div className="kpi-grid">
        <KpiCard
          title="Current Carrying Cost / yr"
          value={`$${Number(cs.current_annual_carrying_cost).toLocaleString(undefined, { maximumFractionDigits: 0 })}`}
          subtitle={`On $${Number(cs.current_inventory_value).toLocaleString(undefined, { maximumFractionDigits: 0 })} inventory`}
        />
        <KpiCard
          title="Optimized Carrying Cost / yr"
          value={`$${Number(cs.recommended_annual_carrying_cost).toLocaleString(undefined, { maximumFractionDigits: 0 })}`}
          subtitle={`Saves $${Number(cs.annual_carrying_savings).toLocaleString(undefined, { maximumFractionDigits: 0 })}/yr on overstock`}
          variant="success"
        />
        <KpiCard
          title="Avoided Emergency Premiums"
          value={`$${Number(cs.avoided_emergency_procurement_cost).toLocaleString(undefined, { maximumFractionDigits: 0 })}`}
          subtitle="40% rush-order surcharge avoided"
          variant="success"
        />
        <KpiCard
          title="Avoided Downtime Exposure"
          value={`$${Number(cs.estimated_avoided_downtime_cost).toLocaleString(undefined, { maximumFractionDigits: 0 })}`}
          subtitle={`Total Benefit: $${Number(cs.total_projected_annual_benefit).toLocaleString(undefined, { maximumFractionDigits: 0 })}`}
          variant="success"
        />
      </div>

      <div className="panel">
        <h3>Spare Parts Reorder Recommendations &amp; Shortage Forecast</h3>
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Part</th>
                <th>Machine</th>
                <th>Stock</th>
                <th>30d Demand</th>
                <th>Safety</th>
                <th>ROP</th>
                <th>Lead</th>
                <th>Supply</th>
                <th>Shortage Date</th>
                <th>Reorder Date</th>
                <th>Order Qty</th>
                <th>Est. Cost</th>
                <th>Emergency</th>
                <th>Decision</th>
                <th>Approved Qty</th>
              </tr>
            </thead>
            <tbody>
              {data.reorder_plan.map((r) => (
                <tr key={r.part_id}>
                  <td><strong>{r.part_id}</strong> — {r.part_name}</td>
                  <td>{r.machine_id}</td>
                  <td>{r.available_quantity}</td>
                  <td>{r.predicted_monthly_demand}</td>
                  <td>{r.safety_stock}</td>
                  <td>{r.reorder_point}</td>
                  <td>{r.vendor_lead_time_days}d</td>
                  <td>{r.days_of_supply}d</td>
                  <td>{r.potential_shortage_date}</td>
                  <td><strong>{r.suggested_reorder_date}</strong></td>
                  <td><strong>{r.recommended_reorder_qty}</strong></td>
                  <td>${Number(r.procurement_cost_est).toLocaleString()}</td>
                  <td>{r.emergency_warning ? <StatusBadge label="CRITICAL" /> : "No"}</td>
                  <td><StatusBadge label={r.manager_decision} /></td>
                  <td>{r.approved_qty}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="grid-2">
        <div className="panel">
          <h3>Manager Reorder Approval Action</h3>
          <form onSubmit={handleSaveDecision}>
            <div className="controls-row">
              <div className="field">
                <label>Select Spare Part</label>
                <select value={selectedPart} onChange={(e) => setSelectedPart(e.target.value)}>
                  {selectList.map((p) => (
                    <option key={p.part_id} value={p.part_id}>{p.part_id} — {p.part_name}</option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label>Decision</label>
                <select value={decision} onChange={(e) => setDecision(e.target.value)}>
                  <option value="Accepted">Accepted</option>
                  <option value="Modified">Modified</option>
                  <option value="Rejected">Rejected</option>
                </select>
              </div>
              <div className="field">
                <label>
                  Approved Quantity (AI Recommended: {currentPart?.recommended_reorder_qty ?? 0})
                </label>
                <input
                  type="number"
                  min="0"
                  disabled={decision === "Rejected"}
                  value={decision === "Rejected" ? 0 : approvedQty}
                  onChange={(e) => setApprovedQty(e.target.value)}
                />
              </div>
              <div className="field">
                <label>Manager Notes</label>
                <input type="text" value={notes} onChange={(e) => setNotes(e.target.value)} />
              </div>
            </div>
            <button type="submit" className="btn">Save Decision to SQLite</button>
          </form>
        </div>

        <div className="panel">
          <h3>Financial Comparison &amp; Assumptions</h3>
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={costBars}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="name" fontSize={11} />
              <YAxis fontSize={11} />
              <Tooltip formatter={(v) => `$${Number(v).toLocaleString()}`} />
              <Bar dataKey="amount" name="Amount ($)">
                {costBars.map((entry, idx) => (
                  <Cell key={idx} fill={entry.color} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
          <p style={{ fontSize: "0.78rem", color: "#64748b", margin: "8px 0 0" }}>
            Assumptions: {Math.round(asm.annual_carrying_cost_rate * 100)}% annual carrying rate | +
            {Math.round(asm.emergency_expedite_surcharge * 100)}% emergency expedite surcharge |{" "}
            {asm.review_cycle_days}-day order cycle.
          </p>
        </div>
      </div>

      <div className="panel">
        <h3>Supply Chain &amp; Critical Dependency Risk Matrix</h3>
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Part ID</th>
                <th>Part Name</th>
                <th>Machine</th>
                <th>Criticality</th>
                <th>Supplier</th>
                <th>Lead Time</th>
                <th>Days Supply</th>
                <th>Risk Score</th>
                <th>Vulnerability Reason</th>
              </tr>
            </thead>
            <tbody>
              {data.risk_matrix.slice(0, 12).map((r) => (
                <tr key={r.part_id}>
                  <td><strong>{r.part_id}</strong></td>
                  <td>{r.part_name}</td>
                  <td>{r.machine_id}</td>
                  <td><StatusBadge label={r.machine_criticality} /></td>
                  <td>{r.supplier_name}</td>
                  <td>{r.vendor_lead_time_days}d</td>
                  <td>{r.days_of_supply}d</td>
                  <td><strong>{r.supply_risk_score}</strong></td>
                  <td>{r.vulnerability_reason}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
