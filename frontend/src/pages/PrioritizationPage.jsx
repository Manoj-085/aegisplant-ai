import React, { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiGet } from "../api";
import StatusBadge from "../components/StatusBadge";

export default function PrioritizationPage({ refreshTrigger, weeklyTechHours, onTechHoursChange }) {
  const [data, setData] = useState(null);
  const [selectedMid, setSelectedMid] = useState("M001");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setLoading(true);
    apiGet(`/api/priorities?weekly_tech_hours=${encodeURIComponent(weeklyTechHours)}`)
      .then((res) => {
        if (!active) return;
        setData(res);
        if (res.priorities.length > 0 && !res.priorities.some((m) => m.machine_id === selectedMid)) {
          setSelectedMid(res.priorities[0].machine_id);
        }
      })
      .catch((err) => active && setError(err.message))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, [weeklyTechHours, refreshTrigger]);

  if (loading) return <div className="spinner">Computing Maintenance Priorities...</div>;
  if (error) return <div className="error-banner">{error}</div>;
  if (!data) return null;

  const top12 = [...data.priorities]
    .slice(0, 12)
    .reverse()
    .map((r) => ({ ...r, label: `${r.machine_id} ${r.machine_name}` }));

  const rationaleRow = data.priorities.find((r) => r.machine_id === selectedMid) || data.priorities[0];

  return (
    <div>
      <div className="page-header">
        <h1>Intelligent Maintenance Prioritization Engine</h1>
        <p>
          Transparent 100-point decision-support scoring combining failure risk, production impact, parts readiness, and technician capacity.
        </p>
      </div>

      <div className="panel">
        <div className="controls-row" style={{ alignItems: "center" }}>
          <div className="field" style={{ maxWidth: 420 }}>
            <label>Available Weekly Maintenance Technician Capacity: <strong>{weeklyTechHours} hours</strong></label>
            <input
              type="range"
              min="20"
              max="240"
              step="10"
              value={weeklyTechHours}
              onChange={(e) => onTechHoursChange(Number(e.target.value))}
            />
          </div>
        </div>

        <div className="info-banner" style={{ marginBottom: 0 }}>
          <strong>Score Formula (Transparent &amp; Auditable):</strong>{" "}
          <code>Priority Score (0–100)</code> = <code>Failure Risk (35%)</code> +{" "}
          <code>Criticality &amp; Downtime Cost (25%)</code> + <code>PM Overdue &amp; Failure History (18%)</code> +{" "}
          <code>Spare Parts Shortage Bottleneck (12%)</code> + <code>Work Order Backlog (10%)</code>.
        </div>
      </div>

      <div className="panel">
        <h3>Priority Score Decomposition by Asset</h3>
        <ResponsiveContainer width="100%" height={390}>
          <BarChart data={top12} layout="vertical" margin={{ left: 30 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
            <XAxis type="number" domain={[0, 100]} fontSize={12} />
            <YAxis type="category" dataKey="label" width={220} fontSize={11} />
            <Tooltip />
            <Legend />
            <Bar dataKey="pts_failure" stackId="a" name="Failure Risk (/35)" fill="#dc2626" />
            <Bar dataKey="pts_impact" stackId="a" name="Production Impact (/25)" fill="#1d4ed8" />
            <Bar dataKey="pts_urgency" stackId="a" name="PM Urgency (/18)" fill="#ea580c" />
            <Bar dataKey="pts_parts" stackId="a" name="Parts Bottleneck (/12)" fill="#d97706" />
            <Bar dataKey="pts_backlog" stackId="a" name="WO Backlog (/10)" fill="#475569" />
          </BarChart>
        </ResponsiveContainer>
      </div>

      <div className="panel">
        <h3>Ranked Maintenance Queue</h3>
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Rank</th>
                <th>Machine</th>
                <th>Band</th>
                <th>Score</th>
                <th>Risk %</th>
                <th>Downtime $/hr</th>
                <th>Parts Readiness</th>
                <th>Shortage Parts</th>
                <th>Est. Hrs</th>
                <th>Resource Plan</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {data.priorities.map((r) => (
                <tr key={r.machine_id}>
                  <td>{r.priority_rank}</td>
                  <td><strong>{r.machine_id}</strong> — {r.machine_name}</td>
                  <td><StatusBadge label={r.priority_band} /></td>
                  <td><strong>{r.priority_score}</strong></td>
                  <td>{r.failure_prob_pct}%</td>
                  <td>${Number(r.downtime_cost_per_hr).toLocaleString()}</td>
                  <td><StatusBadge label={r.parts_readiness} /></td>
                  <td>{r.shortage_part_ids}</td>
                  <td>{r.est_repair_hours}h</td>
                  <td><StatusBadge label={r.resource_allocation} /></td>
                  <td>{r.recommended_action}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {rationaleRow ? (
        <div className="panel">
          <h3>View Priority Score Rationale</h3>
          <div className="controls-row">
            <div className="field" style={{ maxWidth: 320 }}>
              <label>Machine</label>
              <select value={selectedMid} onChange={(e) => setSelectedMid(e.target.value)}>
                {data.priorities.map((r) => (
                  <option key={r.machine_id} value={r.machine_id}>{r.machine_id} — {r.machine_name}</option>
                ))}
              </select>
            </div>
          </div>
          <p style={{ margin: 0 }}>
            <strong>{rationaleRow.machine_id} ({rationaleRow.priority_band} — {rationaleRow.priority_score}/100):</strong>{" "}
            {rationaleRow.priority_explanation}
          </p>
        </div>
      ) : null}
    </div>
  );
}
