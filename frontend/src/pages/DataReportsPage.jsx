import React, { useEffect, useState } from "react";
import { apiGet, apiPost, apiUploadCsv, getDownloadUrl } from "../api";

export default function DataReportsPage({ refreshTrigger, onDataMutated }) {
  const [tab, setTab] = useState("upload");
  const [prov, setProv] = useState(null);
  const [targetTable, setTargetTable] = useState("machines");
  const [file, setFile] = useState(null);
  const [reportMd, setReportMd] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [statusMsg, setStatusMsg] = useState("");

  useEffect(() => {
    let active = true;
    setLoading(true);
    Promise.all([apiGet("/api/data/provenance"), apiGet("/api/reports/executive")])
      .then(([pRes, rRes]) => {
        if (!active) return;
        setProv(pRes);
        setReportMd(rRes.markdown || "");
      })
      .catch((err) => active && setError(err.message))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, [refreshTrigger]);

  async function handleUpload(e) {
    e.preventDefault();
    if (!file) {
      setError("Please select a CSV file first.");
      return;
    }
    setError("");
    setStatusMsg("");
    try {
      const res = await apiUploadCsv(targetTable, file);
      setStatusMsg(res.message);
      setFile(null);
      onDataMutated();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleResetSynthetic() {
    setError("");
    setStatusMsg("");
    try {
      const res = await apiPost("/api/data/reset-synthetic", {});
      setStatusMsg(res.message);
      onDataMutated();
    } catch (err) {
      setError(err.message);
    }
  }

  if (loading) return <div className="spinner">Loading Data Provenance &amp; Reports...</div>;

  const schemaCols = prov?.schemas?.[targetTable] || [];

  return (
    <div>
      <div className="page-header">
        <h1>Data Management, Reports &amp; TCS Presentation Brief</h1>
        <p>Import production CSVs, download executive reports, or review the TCS Industry Challenge architecture brief.</p>
      </div>

      {error ? <div className="error-banner">{error}</div> : null}
      {statusMsg ? <div className="success-banner">{statusMsg}</div> : null}

      <div className="tabs">
        <button className={`tab-btn ${tab === "upload" ? "active" : ""}`} onClick={() => setTab("upload")}>
          CSV Upload &amp; Provenance
        </button>
        <button className={`tab-btn ${tab === "reports" ? "active" : ""}`} onClick={() => setTab("reports")}>
          Downloadable Reports
        </button>
        <button className={`tab-btn ${tab === "tcs" ? "active" : ""}`} onClick={() => setTab("tcs")}>
          TCS Challenge Evaluation Brief
        </button>
      </div>

      {tab === "upload" ? (
        <div>
          <div className="panel">
            <h3>Dataset Provenance</h3>
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Table</th>
                    <th>Source Type</th>
                    <th>Row Count</th>
                    <th>Last Updated</th>
                  </tr>
                </thead>
                <tbody>
                  {(prov?.provenance || []).map((row) => (
                    <tr key={row.table_name}>
                      <td><strong>{row.table_name}</strong></td>
                      <td>{row.source_type}</td>
                      <td>{row.row_count}</td>
                      <td>{row.updated_at}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="grid-2">
            <div className="panel">
              <h3>Upload Production CSV</h3>
              <form onSubmit={handleUpload}>
                <div className="field" style={{ marginBottom: 10 }}>
                  <label>Select Target Dataset Table</label>
                  <select value={targetTable} onChange={(e) => setTargetTable(e.target.value)}>
                    {Object.keys(prov?.schemas || {}).map((t) => (
                      <option key={t} value={t}>{t}</option>
                    ))}
                  </select>
                </div>
                <p style={{ fontSize: "0.78rem", color: "#475569" }}>
                  <strong>Required columns:</strong> <code>{schemaCols.join(", ")}</code>
                </p>
                <div className="field" style={{ marginBottom: 12 }}>
                  <label>CSV File</label>
                  <input type="file" accept=".csv" onChange={(e) => setFile(e.target.files?.[0] || null)} />
                </div>
                <button type="submit" className="btn">Import CSV into SQLite &amp; Retrain Models</button>
              </form>
            </div>

            <div className="panel">
              <h3>CSV Templates &amp; Demo Reset</h3>
              <p style={{ fontSize: "0.86rem", color: "#475569" }}>
                Download schema-ready CSV templates or restore the deterministic synthetic manufacturing dataset.
              </p>
              <div style={{ display: "flex", flexDirection: "column", gap: 10, alignItems: "flex-start" }}>
                <a className="btn btn-outline" href={getDownloadUrl(`/api/data/template/${encodeURIComponent(targetTable)}`)}>
                  Download &apos;{targetTable}&apos; CSV Template
                </a>
                <button type="button" className="btn btn-secondary" onClick={handleResetSynthetic}>
                  Restore Default Synthetic Manufacturing Dataset
                </button>
              </div>
            </div>
          </div>
        </div>
      ) : null}

      {tab === "reports" ? (
        <div className="panel">
          <h3>Download Executive Decision Reports &amp; Operational Exports</h3>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 10, marginBottom: 16 }}>
            <a className="btn" href={getDownloadUrl("/api/reports/executive?download=true")}>
              Executive Summary Report (.md)
            </a>
            <a className="btn btn-outline" href={getDownloadUrl("/api/reports/export/priorities")}>
              Maintenance Priority Queue (.csv)
            </a>
            <a className="btn btn-outline" href={getDownloadUrl("/api/reports/export/reorder_plan")}>
              Spare Parts Reorder Plan (.csv)
            </a>
            <a className="btn btn-outline" href={getDownloadUrl("/api/reports/export/forecasts")}>
              Demand Forecasts (.csv)
            </a>
          </div>
          <h4>Executive Report Preview</h4>
          <pre
            style={{
              background: "#f8fafc",
              border: "1px solid #e2e8f0",
              borderRadius: 8,
              padding: 14,
              whiteSpace: "pre-wrap",
              fontSize: "0.82rem",
              maxHeight: 440,
              overflowY: "auto",
            }}
          >
            {reportMd}
          </pre>
        </div>
      ) : null}

      {tab === "tcs" ? (
        <div className="panel" style={{ lineHeight: 1.65 }}>
          <h2>TCS Industry Challenge — Solution &amp; Architecture Summary</h2>
          <h3>1. Problem &amp; Solution Overview</h3>
          <p>
            Unplanned machine breakdowns and spare-part stockouts cause costly production stoppages, while overstocking ties up working capital.{" "}
            <strong>AegisPlant AI</strong> integrates asset telemetry, work orders, production schedules, vendor lead times, and inventory levels into one explainable manufacturing decision-support platform.
          </p>
          <h3>2. Full-Stack Architecture (React.js + FastAPI + SQLite + Scikit-learn)</h3>
          <ul>
            <li><strong>Frontend (React.js + Recharts):</strong> Responsive 9-module manufacturing cockpit communicating via REST JSON calls.</li>
            <li><strong>REST API (Python FastAPI + Uvicorn):</strong> Validated endpoints with thread-safe ML caching and single-URL static SPA serving for Render.</li>
            <li><strong>Persistence (SQLite):</strong> 6 interconnected manufacturing tables + manager PO approvals + schema-validated CSV ingestion.</li>
            <li><strong>AI/ML Intelligence (Scikit-learn + Statsmodels):</strong> Out-of-time validated Demand Forecasting &amp; Calibrated Predictive Maintenance with local XAI attribution.</li>
          </ul>
          <h3>3. Live Demonstration Walkthrough</h3>
          <ol>
            <li>Open <strong>Executive Dashboard</strong> to observe Critical Alerts on <code>M001</code> and <code>SP001</code> / <code>SP005</code>.</li>
            <li>Inspect <strong>Predictive Maintenance</strong> and select <code>M001</code> to review calibrated failure probability and XAI sensor attribution.</li>
            <li>Inspect <strong>AI Demand Forecasting</strong> for <code>SP001</code> to examine 6-month trajectories and out-of-time RMSE/R² benchmarks.</li>
            <li>Open <strong>Maintenance Prioritization</strong> and adjust technician hours to observe capacity-constrained scheduling.</li>
            <li>Open <strong>Reorder &amp; Cost Optimizer</strong> to approve or modify PO quantities and review annual cost savings.</li>
            <li>Open <strong>What-If &amp; AI Assistant</strong> to simulate a +14 day vendor delay and ask <em>&quot;Why is M001 marked critical?&quot;</em>.</li>
          </ol>
        </div>
      ) : null}
    </div>
  );
}
