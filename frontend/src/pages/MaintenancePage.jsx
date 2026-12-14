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
import { apiGet } from "../api";
import StatusBadge from "../components/StatusBadge";
import XaiPanel from "../components/XaiPanel";

export default function MaintenancePage({ refreshTrigger }) {
  const [data, setData] = useState(null);
  const [selectedMid, setSelectedMid] = useState("M001");
  const [detail, setDetail] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setLoading(true);
    apiGet("/api/maintenance")
      .then((res) => {
        if (!active) return;
        setData(res);
        if (res.machine_predictions.length > 0 && !res.machine_predictions.some((m) => m.machine_id === selectedMid)) {
          setSelectedMid(res.machine_predictions[0].machine_id);
        }
      })
      .catch((err) => active && setError(err.message))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, [refreshTrigger]);

  useEffect(() => {
    if (!selectedMid) return;
    let active = true;
    apiGet(`/api/maintenance/${encodeURIComponent(selectedMid)}`)
      .then((res) => active && setDetail(res))
      .catch((err) => active && setError(err.message));
    return () => {
      active = false;
    };
  }, [selectedMid, refreshTrigger]);

  if (loading) return <div className="spinner">Running Predictive Maintenance Models...</div>;
  if (error) return <div className="error-banner">{error}</div>;
  if (!data) return null;

  const cm = data.confusion_matrix;
  const localDrivers = (detail?.explanation?.contributions || []).slice(0, 8).reverse();

  return (
    <div>
      <div className="page-header">
        <h1>Predictive Maintenance &amp; Equipment Health Risk</h1>
        <p>Calibrated 14-day machine failure probability predictions with sensor-level explainability.</p>
      </div>

      <div className="grid-3">
        <div className="panel">
          <h3>Classifier Benchmark (Time-Split Test)</h3>
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Model</th>
                  <th>Acc</th>
                  <th>Prec</th>
                  <th>Rec</th>
                  <th>F1</th>
                  <th>AUC</th>
                </tr>
              </thead>
              <tbody>
                {data.model_comparison.map((m) => (
                  <tr key={m.Model}>
                    <td>
                      <strong>{m.Model}</strong> {m.Selected ? "★" : ""}
                    </td>
                    <td>{m.Accuracy}</td>
                    <td>{m.Precision}</td>
                    <td>{m.Recall}</td>
                    <td>{m.F1_Score}</td>
                    <td>{m.ROC_AUC}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="panel">
          <h3>Confusion Matrix ({data.best_model_name})</h3>
          <div className="cm-grid">
            <div className="cm-cell" style={{ background: "#eff6ff" }}>
              <div className="kpi-title">True Negative (Healthy)</div>
              <div className="cm-num">{cm.tn}</div>
            </div>
            <div className="cm-cell" style={{ background: "#fff7ed" }}>
              <div className="kpi-title">False Positive</div>
              <div className="cm-num">{cm.fp}</div>
            </div>
            <div className="cm-cell" style={{ background: "#fef2f2" }}>
              <div className="kpi-title">False Negative</div>
              <div className="cm-num">{cm.fn}</div>
            </div>
            <div className="cm-cell" style={{ background: "#f0fdf4" }}>
              <div className="kpi-title">True Positive (Failure)</div>
              <div className="cm-num">{cm.tp}</div>
            </div>
          </div>
        </div>

        <div className="panel">
          <h3>Top Risk Factors (Global)</h3>
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={[...data.global_feature_importance].slice(0, 7).reverse()} layout="vertical" margin={{ left: 20 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis type="number" fontSize={11} unit="%" />
              <YAxis type="category" dataKey="label" width={155} fontSize={10} />
              <Tooltip />
              <Bar dataKey="importance_pct" name="Importance (%)" fill="#1e293b" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="panel">
        <h3>Fleet Risk Assessment</h3>
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Machine</th>
                <th>Type</th>
                <th>Criticality</th>
                <th>Temp (°C)</th>
                <th>Vib (mm/s)</th>
                <th>Pressure</th>
                <th>Days Since PM</th>
                <th>Prev Fails</th>
                <th>Failure Prob</th>
                <th>Risk Level</th>
                <th>Primary Risk Driver</th>
              </tr>
            </thead>
            <tbody>
              {data.machine_predictions.map((m) => (
                <tr key={m.machine_id}>
                  <td><strong>{m.machine_id}</strong> — {m.machine_name}</td>
                  <td>{m.machine_type}</td>
                  <td><StatusBadge label={m.criticality} /></td>
                  <td>{m.temperature_c}</td>
                  <td>{m.vibration_mms}</td>
                  <td>{m.pressure_bar}</td>
                  <td>{m.days_since_last_pm}</td>
                  <td>{m.previous_failures}</td>
                  <td><strong>{m.failure_prob_pct}%</strong></td>
                  <td><StatusBadge label={m.risk_level} /></td>
                  <td>{m.primary_risk_driver}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="panel">
        <h3>Inspect Machine Risk Explainability</h3>
        <div className="controls-row">
          <div className="field" style={{ maxWidth: 440 }}>
            <label>Select Machine</label>
            <select value={selectedMid} onChange={(e) => setSelectedMid(e.target.value)}>
              {data.machine_predictions.map((m) => (
                <option key={m.machine_id} value={m.machine_id}>
                  {m.machine_id} — {m.machine_name} ({m.risk_level})
                </option>
              ))}
            </select>
          </div>
        </div>

        {detail ? (
          <div className="grid-2">
            <XaiPanel
              explanation={detail.explanation}
              titlePrefix={`Explainable Risk Brief: ${selectedMid} (${detail.explanation.risk_level})`}
            />
            <div className="panel" style={{ marginBottom: 0 }}>
              <h3>Local Risk Drivers — {selectedMid}</h3>
              <ResponsiveContainer width="100%" height={290}>
                <BarChart data={localDrivers} layout="vertical" margin={{ left: 30 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis type="number" fontSize={11} unit="%" />
                  <YAxis type="category" dataKey="label" width={185} fontSize={11} />
                  <Tooltip />
                  <Bar dataKey="risk_impact_pct" name="Risk Shift vs Healthy Fleet (%)">
                    {localDrivers.map((entry, idx) => (
                      <Cell key={idx} fill={entry.risk_impact_pct > 0 ? "#dc2626" : "#16a34a"} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        ) : null}
      </div>
    </div>
  );
}
