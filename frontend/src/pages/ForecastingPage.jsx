import React, { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiGet } from "../api";
import StatusBadge from "../components/StatusBadge";
import XaiPanel from "../components/XaiPanel";

export default function ForecastingPage({ refreshTrigger }) {
  const [overview, setOverview] = useState(null);
  const [selectedPart, setSelectedPart] = useState("SP001");
  const [partDetail, setPartDetail] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setLoading(true);
    apiGet("/api/forecasting")
      .then((res) => {
        if (!active) return;
        setOverview(res);
        if (res.next_month_forecasts.length > 0 && !res.next_month_forecasts.some((p) => p.part_id === selectedPart)) {
          setSelectedPart(res.next_month_forecasts[0].part_id);
        }
      })
      .catch((err) => active && setError(err.message))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, [refreshTrigger]);

  useEffect(() => {
    if (!selectedPart) return;
    let active = true;
    apiGet(`/api/forecasting/${encodeURIComponent(selectedPart)}`)
      .then((res) => active && setPartDetail(res))
      .catch((err) => active && setError(err.message));
    return () => {
      active = false;
    };
  }, [selectedPart, refreshTrigger]);

  if (loading) return <div className="spinner">Running Demand Forecasting Benchmarks...</div>;
  if (error) return <div className="error-banner">{error}</div>;
  if (!overview) return null;

  const contribs = (partDetail?.explanation?.contributions || []).slice(0, 8).reverse();

  return (
    <div>
      <div className="page-header">
        <h1>AI-Based Spare Parts Demand Forecasting</h1>
        <p>Out-of-time validated multi-model benchmark with automated model selection and local XAI explanations.</p>
      </div>

      <div className="grid-2">
        <div className="panel">
          <h3>Model Validation Benchmark (Last 6 Months Holdout)</h3>
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Model</th>
                  <th>MAE</th>
                  <th>RMSE</th>
                  <th>R²</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {overview.model_comparison.map((m) => (
                  <tr key={m.Model}>
                    <td><strong>{m.Model}</strong></td>
                    <td>{m.MAE}</td>
                    <td>{m.RMSE}</td>
                    <td>{m.R2}</td>
                    <td>{m.Selected ? <StatusBadge label="Selected" /> : "Candidate"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="panel">
          <h3>Global Feature Importance (Permutation)</h3>
          <ResponsiveContainer width="100%" height={250}>
            <BarChart data={[...overview.global_feature_importance].slice(0, 8).reverse()} layout="vertical" margin={{ left: 30 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis type="number" fontSize={11} unit="%" />
              <YAxis type="category" dataKey="label" width={185} fontSize={11} />
              <Tooltip />
              <Bar dataKey="importance_pct" name="Importance (%)" fill="#1d4ed8" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="panel">
        <h3>Per-Part Historical Demand, 6-Month Forecast &amp; Explainable AI</h3>
        <div className="controls-row">
          <div className="field" style={{ maxWidth: 440 }}>
            <label>Inspect Spare Part Forecast</label>
            <select value={selectedPart} onChange={(e) => setSelectedPart(e.target.value)}>
              {overview.next_month_forecasts.map((p) => (
                <option key={p.part_id} value={p.part_id}>
                  {p.part_id} — {p.part_name}
                </option>
              ))}
            </select>
          </div>
        </div>

        {partDetail ? (
          <>
            <ResponsiveContainer width="100%" height={300}>
              <ComposedChart data={partDetail.trajectory}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="month" fontSize={11} minTickGap={14} />
                <YAxis fontSize={12} />
                <Tooltip />
                <Legend />
                <Line type="monotone" dataKey="actual_demand" name="Actual Consumption" stroke="#0f172a" strokeWidth={2.5} dot={{ r: 2 }} />
                <Line type="monotone" dataKey="validation_pred" name="Out-of-Time Val Pred" stroke="#0d9488" strokeWidth={2} strokeDasharray="3 3" />
                <Line type="monotone" dataKey="future_forecast" name="AI 6-Month Forecast" stroke="#1d4ed8" strokeWidth={3} strokeDasharray="5 5" />
                <Line type="monotone" dataKey="upper_90" name="90% Upper CI" stroke="#93c5fd" dot={false} />
                <Line type="monotone" dataKey="lower_90" name="90% Lower CI" stroke="#93c5fd" dot={false} />
              </ComposedChart>
            </ResponsiveContainer>

            <div className="grid-2" style={{ marginTop: 16 }}>
              <XaiPanel
                explanation={partDetail.explanation}
                titlePrefix={`Explainable Forecast: ${selectedPart} (${partDetail.explanation.part_name})`}
              />
              <div className="panel" style={{ marginBottom: 0 }}>
                <h3>Local Feature Attribution ({selectedPart})</h3>
                <ResponsiveContainer width="100%" height={290}>
                  <BarChart data={contribs} layout="vertical" margin={{ left: 30 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis type="number" fontSize={11} />
                    <YAxis type="category" dataKey="label" width={185} fontSize={11} />
                    <Tooltip />
                    <Bar dataKey="impact_units" name="Impact (units vs fleet median)">
                      {contribs.map((entry, index) => (
                        <Cell key={index} fill={entry.impact_units >= 0 ? "#dc2626" : "#16a34a"} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </>
        ) : null}
      </div>

      <div className="panel">
        <h3>All Spare Parts — Next-Month Forecast Summary</h3>
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Part ID</th>
                <th>Part Name</th>
                <th>Machine</th>
                <th>Stock</th>
                <th>3M Avg</th>
                <th>Next Month</th>
                <th>AI Forecast</th>
                <th>90% CI</th>
                <th>3M Total</th>
                <th>Trend %</th>
                <th>Top Driver</th>
              </tr>
            </thead>
            <tbody>
              {overview.next_month_forecasts.map((r) => (
                <tr key={r.part_id}>
                  <td><strong>{r.part_id}</strong></td>
                  <td>{r.part_name}</td>
                  <td>{r.machine_id}</td>
                  <td>{r.available_quantity}</td>
                  <td>{r.hist_3m_avg}</td>
                  <td>{r.next_month}</td>
                  <td><strong>{r.predicted_next_month}</strong></td>
                  <td>{r.lower_90}–{r.upper_90}</td>
                  <td>{r.predicted_3m_total}</td>
                  <td>{r.trend_pct >= 0 ? `+${r.trend_pct}%` : `${r.trend_pct}%`}</td>
                  <td>{r.top_driver}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
