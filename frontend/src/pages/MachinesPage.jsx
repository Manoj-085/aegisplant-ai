import React, { useEffect, useMemo, useState } from "react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiGet, apiPost } from "../api";
import StatusBadge from "../components/StatusBadge";

export default function MachinesPage({ refreshTrigger, onDataMutated }) {
  const [fleet, setFleet] = useState(null);
  const [lineFilter, setLineFilter] = useState("All");
  const [critFilter, setCritFilter] = useState("All");
  const [search, setSearch] = useState("");
  const [selectedMid, setSelectedMid] = useState("M001");
  const [telemetry, setTelemetry] = useState(null);
  const [loading, setLoading] = useState(true);
  const [statusMsg, setStatusMsg] = useState("");
  const [error, setError] = useState("");

  // Sensor form state
  const [sensorForm, setSensorForm] = useState({
    machine_id: "M001",
    temperature_c: 88,
    vibration_mms: 7.5,
    pressure_bar: 5.2,
    operating_hours: 19432,
  });

  // Machine upsert form state
  const [machineForm, setMachineForm] = useState({
    machine_id: "M017",
    machine_name: "CNC Vertical Mill #4",
    machine_type: "CNC Machining Center",
    production_line: "Line A - Precision Machining",
    criticality: "High",
    downtime_cost_per_hr: 4500,
    operating_hours: 3200,
    previous_failures: 0,
  });

  useEffect(() => {
    let active = true;
    setLoading(true);
    apiGet("/api/machines")
      .then((res) => {
        if (!active) return;
        setFleet(res);
        if (res.machines.length > 0 && !res.machines.some((m) => m.machine_id === selectedMid)) {
          setSelectedMid(res.machines[0].machine_id);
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
    apiGet(`/api/machines/${encodeURIComponent(selectedMid)}/telemetry`)
      .then((res) => active && setTelemetry(res))
      .catch((err) => active && setError(err.message));
    return () => {
      active = false;
    };
  }, [selectedMid, refreshTrigger]);

  useEffect(() => {
    if (!fleet) return;
    const found = fleet.machines.find((m) => m.machine_id === sensorForm.machine_id);
    if (found) {
      setSensorForm((prev) => ({
        ...prev,
        temperature_c: found.temperature_c,
        vibration_mms: found.vibration_mms,
        pressure_bar: found.pressure_bar,
        operating_hours: Number(found.operating_hours) + 12,
      }));
    }
  }, [sensorForm.machine_id, fleet]);

  const filteredMachines = useMemo(() => {
    if (!fleet) return [];
    return fleet.machines.filter((m) => {
      if (lineFilter !== "All" && m.production_line !== lineFilter) return false;
      if (critFilter !== "All" && m.criticality !== critFilter) return false;
      if (search.trim()) {
        const q = search.trim().toLowerCase();
        if (!m.machine_id.toLowerCase().includes(q) && !m.machine_name.toLowerCase().includes(q)) return false;
      }
      return true;
    });
  }, [fleet, lineFilter, critFilter, search]);

  async function handleSaveSensor(e) {
    e.preventDefault();
    setError("");
    setStatusMsg("");
    try {
      const res = await apiPost(`/api/machines/${encodeURIComponent(sensorForm.machine_id)}/sensors`, {
        temperature_c: Number(sensorForm.temperature_c),
        vibration_mms: Number(sensorForm.vibration_mms),
        pressure_bar: Number(sensorForm.pressure_bar),
        operating_hours: Number(sensorForm.operating_hours),
      });
      setStatusMsg(res.message);
      onDataMutated();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleSaveMachine(e) {
    e.preventDefault();
    setError("");
    setStatusMsg("");
    try {
      const res = await apiPost("/api/machines", {
        ...machineForm,
        downtime_cost_per_hr: Number(machineForm.downtime_cost_per_hr),
        operating_hours: Number(machineForm.operating_hours),
        previous_failures: Number(machineForm.previous_failures),
      });
      setStatusMsg(res.message);
      onDataMutated();
    } catch (err) {
      setError(err.message);
    }
  }

  if (loading) return <div className="spinner">Loading Asset &amp; Machine Registry...</div>;

  return (
    <div>
      <div className="page-header">
        <h1>Asset &amp; Machine Health Management</h1>
        <p>Monitor machine sensor telemetry, failure history, and register or update industrial assets.</p>
      </div>

      {error ? <div className="error-banner">{error}</div> : null}
      {statusMsg ? <div className="success-banner">{statusMsg}</div> : null}

      <div className="panel">
        <div className="controls-row">
          <div className="field">
            <label>Production Line</label>
            <select value={lineFilter} onChange={(e) => setLineFilter(e.target.value)}>
              <option value="All">All</option>
              {(fleet?.production_lines || []).map((l) => (
                <option key={l} value={l}>{l}</option>
              ))}
            </select>
          </div>
          <div className="field">
            <label>Criticality</label>
            <select value={critFilter} onChange={(e) => setCritFilter(e.target.value)}>
              {["All", "Critical", "High", "Medium", "Low"].map((c) => (
                <option key={c} value={c}>{c}</option>
              ))}
            </select>
          </div>
          <div className="field">
            <label>Search Machine ID or Name</label>
            <input
              type="text"
              placeholder="e.g. M001 or Spindle..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
        </div>

        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>ID</th>
                <th>Machine Name</th>
                <th>Type</th>
                <th>Line</th>
                <th>Criticality</th>
                <th>Op Hrs</th>
                <th>Temp (°C)</th>
                <th>Vib (mm/s)</th>
                <th>Pressure</th>
                <th>Last PM</th>
                <th>Prev Fails</th>
                <th>Risk Prob</th>
                <th>Risk Tier</th>
              </tr>
            </thead>
            <tbody>
              {filteredMachines.map((m) => (
                <tr key={m.machine_id}>
                  <td><strong>{m.machine_id}</strong></td>
                  <td>{m.machine_name}</td>
                  <td>{m.machine_type}</td>
                  <td>{m.production_line}</td>
                  <td><StatusBadge label={m.criticality} /></td>
                  <td>{Number(m.operating_hours).toLocaleString()}</td>
                  <td>{m.temperature_c}</td>
                  <td>{m.vibration_mms}</td>
                  <td>{m.pressure_bar}</td>
                  <td>{m.last_maintenance_date}</td>
                  <td>{m.previous_failures}</td>
                  <td>{m.failure_prob_pct}%</td>
                  <td><StatusBadge label={m.risk_level} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="panel">
        <h3>Machine Sensor Telemetry &amp; Maintenance History</h3>
        <div className="controls-row">
          <div className="field" style={{ maxWidth: 420 }}>
            <label>Select Machine for Deep-Dive Telemetry</label>
            <select value={selectedMid} onChange={(e) => setSelectedMid(e.target.value)}>
              {(fleet?.machines || []).map((m) => (
                <option key={m.machine_id} value={m.machine_id}>
                  {m.machine_id} — {m.machine_name}
                </option>
              ))}
            </select>
          </div>
        </div>

        {telemetry ? (
          <>
            <ResponsiveContainer width="100%" height={290}>
              <LineChart data={telemetry.telemetry}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="reading_date" fontSize={11} minTickGap={16} />
                <YAxis fontSize={12} />
                <Tooltip />
                <Legend />
                <Line type="monotone" dataKey="temperature_c" name="Temperature (°C)" stroke="#dc2626" strokeWidth={2} dot={false} />
                <Line type="monotone" dataKey="vibration_scaled" name="Vibration (mm/s x 10)" stroke="#1d4ed8" strokeWidth={2} dot={false} />
                <ReferenceLine y={telemetry.temp_max_limit} stroke="#991b1b" strokeDasharray="4 4" label={`Max Temp (${telemetry.temp_max_limit}°C)`} />
              </LineChart>
            </ResponsiveContainer>

            <h4 style={{ marginTop: 16, marginBottom: 8 }}>
              Maintenance Work Orders for {telemetry.machine_id} ({telemetry.work_orders.length} recent records)
            </h4>
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>WO ID</th>
                    <th>Date</th>
                    <th>Type</th>
                    <th>Failure Mode / Scope</th>
                    <th>Part Used</th>
                    <th>Qty</th>
                    <th>Downtime (h)</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {telemetry.work_orders.map((wo) => (
                    <tr key={wo.work_order_id}>
                      <td>{wo.work_order_id}</td>
                      <td>{wo.created_date}</td>
                      <td>{wo.order_type}</td>
                      <td>{wo.failure_mode}</td>
                      <td>{wo.part_id}</td>
                      <td>{wo.parts_used}</td>
                      <td>{wo.downtime_hours}</td>
                      <td><StatusBadge label={wo.status} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        ) : null}
      </div>

      <div className="grid-2">
        <div className="panel">
          <h3>Log New Sensor Reading (Live SQLite Update)</h3>
          <form onSubmit={handleSaveSensor}>
            <div className="controls-row">
              <div className="field">
                <label>Machine</label>
                <select
                  value={sensorForm.machine_id}
                  onChange={(e) => setSensorForm({ ...sensorForm, machine_id: e.target.value })}
                >
                  {(fleet?.machines || []).map((m) => (
                    <option key={m.machine_id} value={m.machine_id}>{m.machine_id} — {m.machine_name}</option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label>Temperature (°C)</label>
                <input
                  type="number"
                  step="0.1"
                  required
                  value={sensorForm.temperature_c}
                  onChange={(e) => setSensorForm({ ...sensorForm, temperature_c: e.target.value })}
                />
              </div>
              <div className="field">
                <label>Vibration (mm/s)</label>
                <input
                  type="number"
                  step="0.1"
                  required
                  value={sensorForm.vibration_mms}
                  onChange={(e) => setSensorForm({ ...sensorForm, vibration_mms: e.target.value })}
                />
              </div>
              <div className="field">
                <label>Pressure (bar)</label>
                <input
                  type="number"
                  step="0.1"
                  required
                  value={sensorForm.pressure_bar}
                  onChange={(e) => setSensorForm({ ...sensorForm, pressure_bar: e.target.value })}
                />
              </div>
              <div className="field">
                <label>Operating Hours</label>
                <input
                  type="number"
                  step="1"
                  required
                  value={sensorForm.operating_hours}
                  onChange={(e) => setSensorForm({ ...sensorForm, operating_hours: e.target.value })}
                />
              </div>
            </div>
            <button type="submit" className="btn">Save Sensor Reading &amp; Re-score Risk</button>
          </form>
        </div>

        <div className="panel">
          <h3>Register / Update Industrial Machine</h3>
          <form onSubmit={handleSaveMachine}>
            <div className="controls-row">
              <div className="field">
                <label>Machine ID</label>
                <input
                  type="text"
                  required
                  value={machineForm.machine_id}
                  onChange={(e) => setMachineForm({ ...machineForm, machine_id: e.target.value })}
                />
              </div>
              <div className="field">
                <label>Machine Name</label>
                <input
                  type="text"
                  required
                  value={machineForm.machine_name}
                  onChange={(e) => setMachineForm({ ...machineForm, machine_name: e.target.value })}
                />
              </div>
              <div className="field">
                <label>Machine Type</label>
                <select
                  value={machineForm.machine_type}
                  onChange={(e) => setMachineForm({ ...machineForm, machine_type: e.target.value })}
                >
                  {(fleet?.machine_types || []).map((t) => (
                    <option key={t} value={t}>{t}</option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label>Production Line</label>
                <select
                  value={machineForm.production_line}
                  onChange={(e) => setMachineForm({ ...machineForm, production_line: e.target.value })}
                >
                  {(fleet?.production_lines || []).map((l) => (
                    <option key={l} value={l}>{l}</option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label>Criticality</label>
                <select
                  value={machineForm.criticality}
                  onChange={(e) => setMachineForm({ ...machineForm, criticality: e.target.value })}
                >
                  {["Critical", "High", "Medium", "Low"].map((c) => (
                    <option key={c} value={c}>{c}</option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label>Downtime Cost ($/hr)</label>
                <input
                  type="number"
                  min="200"
                  required
                  value={machineForm.downtime_cost_per_hr}
                  onChange={(e) => setMachineForm({ ...machineForm, downtime_cost_per_hr: e.target.value })}
                />
              </div>
              <div className="field">
                <label>Operating Hours</label>
                <input
                  type="number"
                  min="0"
                  required
                  value={machineForm.operating_hours}
                  onChange={(e) => setMachineForm({ ...machineForm, operating_hours: e.target.value })}
                />
              </div>
              <div className="field">
                <label>Previous Failures</label>
                <input
                  type="number"
                  min="0"
                  required
                  value={machineForm.previous_failures}
                  onChange={(e) => setMachineForm({ ...machineForm, previous_failures: e.target.value })}
                />
              </div>
            </div>
            <button type="submit" className="btn">Save Machine to Database</button>
          </form>
        </div>
      </div>
    </div>
  );
}
