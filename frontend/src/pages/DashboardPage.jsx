import React, { useEffect, useState } from "react";
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from "recharts";
import { apiGet } from "../api";
import KpiCard from "../components/KpiCard";
import StatusBadge from "../components/StatusBadge";

export default function DashboardPage({ refreshTrigger }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    apiGet("/api/dashboard")
      .then((res) => {
        if (active) setData(res);
      })
      .catch((err) => {
        if (active) setError(err.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [refreshTrigger]);

  if (loading) return <div className="spinner">Loading Executive Dashboard...</div>;
  if (error) return <div className="error-banner">{error}</div>;
  if (!data) return null;

  const k = data.kpis;

  return (
    <div>
      <div className="page-header">
        <h1>Industrial Maintenance &amp; Spare Parts Executive Dashboard</h1>
        <p>
          Real-time plant intelligence connecting sensor telemetry, failure risk, spare parts demand, and procurement actions.
        </p>
      </div>

      <div className="kpi-grid">
        <KpiCard
          title="Registered Machines"
          value={k.registered_machines}
          subtitle={`${k.critical_machines_count} Production-Critical Assets`}
        />
        <KpiCard
          title="Registered Spare Parts"
          value={k.registered_spare_parts}
          subtitle={`Across ${k.suppliers_count} Industrial Vendors`}
        />
        <KpiCard
          title="Inventory Valuation"
          value={`$${Number(k.current_inventory_value).toLocaleString(undefined, { maximumFractionDigits: 0 })}`}
          subtitle={`Annual Carrying Cost: $${Number(k.current_annual_carrying_cost).toLocaleString(undefined, { maximumFractionDigits: 0 })}`}
        />
        <KpiCard
          title="Critical Shortage Alerts"
          value={k.critical_shortage_alerts}
          subtitle={`${k.low_stock_count} parts below minimum stock level`}
          variant={k.critical_shortage_alerts > 0 ? "alert" : "success"}
        />
      </div>

      <div className="kpi-grid">
        <KpiCard
          title="Predicted Next-Month Demand"
          value={`${Math.round(k.predicted_next_month_demand)} units`}
          subtitle={`Best Model RMSE: ${k.demand_best_rmse}`}
        />
        <KpiCard
          title="High / Critical Risk Machines"
          value={k.high_critical_risk_machines}
          subtitle={`Top Risk: ${k.top_risk_machine_id} (${k.top_risk_prob_pct}%)`}
          variant={k.high_critical_risk_machines > 0 ? "alert" : "success"}
        />
        <KpiCard
          title="Pending Maintenance WOs"
          value={k.pending_work_orders}
          subtitle="Open breakdowns & scheduled PMs"
          variant="warn"
        />
        <KpiCard
          title="Recommended Procurement"
          value={`$${Number(k.recommended_po_spend).toLocaleString(undefined, { maximumFractionDigits: 0 })}`}
          subtitle={`${k.actionable_po_count} POs | Benefit: $${Number(k.total_projected_annual_benefit).toLocaleString(undefined, { maximumFractionDigits: 0 })}`}
          variant="success"
        />
      </div>

      <div className="grid-2">
        <div className="panel">
          <h3>Top 10 High-Demand Parts: Stock vs AI Forecast vs ROP</h3>
          <ResponsiveContainer width="100%" height={300}>
            <ComposedChart data={data.top_parts_comparison}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="part_id" fontSize={12} />
              <YAxis fontSize={12} />
              <Tooltip />
              <Legend />
              <Bar dataKey="available_quantity" name="Available Stock" fill="#1d4ed8" />
              <Bar dataKey="predicted_monthly_demand" name="AI 30d Forecast" fill="#ea580c" />
              <Line type="monotone" dataKey="reorder_point" name="Reorder Point" stroke="#dc2626" strokeWidth={2.5} />
            </ComposedChart>
          </ResponsiveContainer>
        </div>

        <div className="panel">
          <h3>Asset Risk vs Production Downtime Impact</h3>
          <ResponsiveContainer width="100%" height={300}>
            <ScatterChart>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis type="number" dataKey="failure_prob_pct" name="Failure Prob (%)" unit="%" fontSize={12} />
              <YAxis type="number" dataKey="downtime_cost_per_hr" name="Downtime ($/hr)" unit="$" fontSize={12} />
              <ZAxis type="number" dataKey="priority_score" range={[70, 320]} name="Priority Score" />
              <Tooltip
                cursor={{ strokeDasharray: "3 3" }}
                formatter={(val, name) => [name.includes("Downtime") ? `$${val}` : val, name]}
                labelFormatter={(_, payload) =>
                  payload?.[0]?.payload ? `${payload[0].payload.machine_id} — ${payload[0].payload.machine_name}` : ""
                }
              />
              <Scatter
                name="Assets"
                data={data.asset_risk_matrix}
                fill="#1d4ed8"
              />
            </ScatterChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="panel">
        <h3>Plant-Wide Monthly Spare Parts Consumption &amp; 6-Month AI Forecast</h3>
        <ResponsiveContainer width="100%" height={290}>
          <ComposedChart data={data.plant_demand_trend}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
            <XAxis dataKey="month" fontSize={11} minTickGap={18} />
            <YAxis fontSize={12} />
            <Tooltip />
            <Legend />
            <Line type="monotone" dataKey="actual_units" name="Historical Consumption" stroke="#0f172a" strokeWidth={2.5} dot={{ r: 2 }} />
            <Line type="monotone" dataKey="predicted_demand" name="AI Forecasted Demand" stroke="#1d4ed8" strokeWidth={3} strokeDasharray="5 5" />
            <Line type="monotone" dataKey="upper_90" name="90% Upper CI" stroke="#93c5fd" strokeDasharray="3 3" dot={false} />
            <Line type="monotone" dataKey="lower_90" name="90% Lower CI" stroke="#93c5fd" strokeDasharray="3 3" dot={false} />
          </ComposedChart>
        </ResponsiveContainer>
      </div>

      <div className="grid-2">
        <div className="panel">
          <h3>Top Priority Maintenance Queue</h3>
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Rank</th>
                  <th>Machine</th>
                  <th>Priority</th>
                  <th>Score</th>
                  <th>Risk</th>
                  <th>Parts Readiness</th>
                </tr>
              </thead>
              <tbody>
                {data.top_priorities.map((r) => (
                  <tr key={r.machine_id}>
                    <td>{r.priority_rank}</td>
                    <td>
                      <strong>{r.machine_id}</strong> — {r.machine_name}
                    </td>
                    <td>
                      <StatusBadge label={r.priority_band} />
                    </td>
                    <td>{r.priority_score}/100</td>
                    <td>{r.failure_prob_pct}%</td>
                    <td>
                      <StatusBadge label={r.parts_readiness} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="panel">
          <h3>Urgent Procurement Actions</h3>
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Part</th>
                  <th>Machine</th>
                  <th>Stock</th>
                  <th>ROP</th>
                  <th>Order Qty</th>
                  <th>Reorder Date</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {data.urgent_procurement.map((r) => (
                  <tr key={r.part_id}>
                    <td>
                      <strong>{r.part_id}</strong> — {r.part_name}
                    </td>
                    <td>{r.machine_id}</td>
                    <td>{r.available_quantity}</td>
                    <td>{r.reorder_point}</td>
                    <td>
                      <strong>{r.recommended_reorder_qty}</strong>
                    </td>
                    <td>{r.suggested_reorder_date}</td>
                    <td>
                      <StatusBadge label={r.stock_status} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
