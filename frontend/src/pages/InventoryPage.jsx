import React, { useEffect, useMemo, useState } from "react";
import { apiGet, apiPost } from "../api";
import StatusBadge from "../components/StatusBadge";

export default function InventoryPage({ refreshTrigger, onDataMutated }) {
  const [inv, setInv] = useState(null);
  const [statusFilter, setStatusFilter] = useState("All");
  const [catFilter, setCatFilter] = useState("All");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [statusMsg, setStatusMsg] = useState("");

  const [adjustForm, setAdjustForm] = useState({
    part_id: "SP001",
    transaction_type: "consume",
    quantity: 1,
    reason: "Corrective maintenance issue",
  });

  const [partForm, setPartForm] = useState({
    part_id: "SP025",
    part_name: "High-Torque Coupling Kit",
    category: "Mechanical",
    machine_id: "M001",
    available_quantity: 6,
    min_stock_level: 4,
    unit_price: 250,
    supplier_name: "SKF Precision Industrial",
    vendor_lead_time_days: 14,
  });

  useEffect(() => {
    let active = true;
    setLoading(true);
    apiGet("/api/inventory")
      .then((res) => active && setInv(res))
      .catch((err) => active && setError(err.message))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, [refreshTrigger]);

  const filteredParts = useMemo(() => {
    if (!inv) return [];
    return inv.parts.filter((p) => {
      if (statusFilter !== "All" && p.stock_status !== statusFilter) return false;
      if (catFilter !== "All" && p.category !== catFilter) return false;
      if (search.trim()) {
        const q = search.trim().toLowerCase();
        if (
          !p.part_id.toLowerCase().includes(q) &&
          !p.part_name.toLowerCase().includes(q) &&
          !p.supplier_name.toLowerCase().includes(q)
        ) {
          return false;
        }
      }
      return true;
    });
  }, [inv, statusFilter, catFilter, search]);

  async function handleAdjustStock(e) {
    e.preventDefault();
    setError("");
    setStatusMsg("");
    try {
      const res = await apiPost(`/api/inventory/parts/${encodeURIComponent(adjustForm.part_id)}/adjust`, {
        transaction_type: adjustForm.transaction_type,
        quantity: Number(adjustForm.quantity),
        reason: adjustForm.reason,
      });
      setStatusMsg(res.message);
      onDataMutated();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleSavePart(e) {
    e.preventDefault();
    setError("");
    setStatusMsg("");
    try {
      const res = await apiPost("/api/inventory/parts", {
        ...partForm,
        available_quantity: Number(partForm.available_quantity),
        min_stock_level: Number(partForm.min_stock_level),
        unit_price: Number(partForm.unit_price),
        vendor_lead_time_days: Number(partForm.vendor_lead_time_days),
      });
      setStatusMsg(res.message);
      onDataMutated();
    } catch (err) {
      setError(err.message);
    }
  }

  if (loading) return <div className="spinner">Loading Smart Spare Parts Inventory...</div>;

  return (
    <div>
      <div className="page-header">
        <h1>Smart Spare Parts Inventory Monitoring</h1>
        <p>Track stock quantities, minimum thresholds, vendor lead times, consumption logs, and valuation.</p>
      </div>

      {error ? <div className="error-banner">{error}</div> : null}
      {statusMsg ? <div className="success-banner">{statusMsg}</div> : null}

      <div className="panel">
        <div className="controls-row">
          <div className="field">
            <label>Filter Stock Status</label>
            <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
              <option value="All">All</option>
              {(inv?.stock_statuses || []).map((s) => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>
          </div>
          <div className="field">
            <label>Filter Category</label>
            <select value={catFilter} onChange={(e) => setCatFilter(e.target.value)}>
              <option value="All">All</option>
              {(inv?.categories || []).map((c) => (
                <option key={c} value={c}>{c}</option>
              ))}
            </select>
          </div>
          <div className="field">
            <label>Search Part ID, Name, or Supplier</label>
            <input
              type="text"
              placeholder="e.g. SP001, Bearing, SKF..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
        </div>

        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Part ID</th>
                <th>Part Name</th>
                <th>Category</th>
                <th>Machine</th>
                <th>Stock</th>
                <th>Min Stock</th>
                <th>ROP</th>
                <th>Value ($)</th>
                <th>Supplier</th>
                <th>Lead Time</th>
                <th>Days Supply</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {filteredParts.map((p) => (
                <tr key={p.part_id}>
                  <td><strong>{p.part_id}</strong></td>
                  <td>{p.part_name}</td>
                  <td>{p.category}</td>
                  <td>{p.machine_id}</td>
                  <td>{p.available_quantity}</td>
                  <td>{p.min_stock_level}</td>
                  <td>{p.reorder_point}</td>
                  <td>${Number(p.inventory_value).toLocaleString()}</td>
                  <td>{p.supplier_name}</td>
                  <td>{p.vendor_lead_time_days}d</td>
                  <td>{p.days_of_supply}d</td>
                  <td><StatusBadge label={p.stock_status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="grid-2">
        <div className="panel">
          <h3>Record Spare Part Usage or Stock Receipt</h3>
          <form onSubmit={handleAdjustStock}>
            <div className="controls-row">
              <div className="field">
                <label>Select Part</label>
                <select
                  value={adjustForm.part_id}
                  onChange={(e) => setAdjustForm({ ...adjustForm, part_id: e.target.value })}
                >
                  {(inv?.parts || []).map((p) => (
                    <option key={p.part_id} value={p.part_id}>{p.part_id} — {p.part_name}</option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label>Transaction Type</label>
                <select
                  value={adjustForm.transaction_type}
                  onChange={(e) => setAdjustForm({ ...adjustForm, transaction_type: e.target.value })}
                >
                  <option value="consume">Consume (Issue to Maintenance)</option>
                  <option value="receive">Receive (Vendor Delivery)</option>
                </select>
              </div>
              <div className="field">
                <label>Quantity</label>
                <input
                  type="number"
                  min="1"
                  required
                  value={adjustForm.quantity}
                  onChange={(e) => setAdjustForm({ ...adjustForm, quantity: e.target.value })}
                />
              </div>
              <div className="field">
                <label>Work Order / Reason</label>
                <input
                  type="text"
                  required
                  value={adjustForm.reason}
                  onChange={(e) => setAdjustForm({ ...adjustForm, reason: e.target.value })}
                />
              </div>
            </div>
            <button type="submit" className="btn">Update Inventory</button>
          </form>
        </div>

        <div className="panel">
          <h3>Register / Update Spare Part</h3>
          <form onSubmit={handleSavePart}>
            <div className="controls-row">
              <div className="field">
                <label>Part ID</label>
                <input type="text" required value={partForm.part_id} onChange={(e) => setPartForm({ ...partForm, part_id: e.target.value })} />
              </div>
              <div className="field">
                <label>Part Name</label>
                <input type="text" required value={partForm.part_name} onChange={(e) => setPartForm({ ...partForm, part_name: e.target.value })} />
              </div>
              <div className="field">
                <label>Category</label>
                <select value={partForm.category} onChange={(e) => setPartForm({ ...partForm, category: e.target.value })}>
                  {(inv?.categories || ["Mechanical"]).map((c) => (
                    <option key={c} value={c}>{c}</option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label>Associated Machine</label>
                <select value={partForm.machine_id} onChange={(e) => setPartForm({ ...partForm, machine_id: e.target.value })}>
                  {(inv?.machine_ids || ["M001"]).map((m) => (
                    <option key={m} value={m}>{m}</option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label>Available Qty</label>
                <input type="number" min="0" required value={partForm.available_quantity} onChange={(e) => setPartForm({ ...partForm, available_quantity: e.target.value })} />
              </div>
              <div className="field">
                <label>Min Stock Level</label>
                <input type="number" min="1" required value={partForm.min_stock_level} onChange={(e) => setPartForm({ ...partForm, min_stock_level: e.target.value })} />
              </div>
              <div className="field">
                <label>Unit Price ($)</label>
                <input type="number" min="1" step="0.01" required value={partForm.unit_price} onChange={(e) => setPartForm({ ...partForm, unit_price: e.target.value })} />
              </div>
              <div className="field">
                <label>Supplier Name</label>
                <input type="text" required value={partForm.supplier_name} onChange={(e) => setPartForm({ ...partForm, supplier_name: e.target.value })} />
              </div>
              <div className="field">
                <label>Vendor Lead Time (days)</label>
                <input type="number" min="1" max="180" required value={partForm.vendor_lead_time_days} onChange={(e) => setPartForm({ ...partForm, vendor_lead_time_days: e.target.value })} />
              </div>
            </div>
            <button type="submit" className="btn">Save Spare Part</button>
          </form>
        </div>
      </div>
    </div>
  );
}
