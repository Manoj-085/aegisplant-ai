import React, { useEffect, useState } from "react";
import { Menu, RefreshCw, Settings } from "lucide-react";
import { apiGet } from "./api";
import DashboardPage from "./pages/DashboardPage";
import MachinesPage from "./pages/MachinesPage";
import InventoryPage from "./pages/InventoryPage";
import ForecastingPage from "./pages/ForecastingPage";
import MaintenancePage from "./pages/MaintenancePage";
import PrioritizationPage from "./pages/PrioritizationPage";
import ReorderCostPage from "./pages/ReorderCostPage";
import WhatIfAssistantPage from "./pages/WhatIfAssistantPage";
import DataReportsPage from "./pages/DataReportsPage";

const NAV_ITEMS = [
  { id: "dashboard", path: "/dashboard", label: "1. Executive Dashboard" },
  { id: "machines", path: "/machines", label: "2. Asset & Machine Health" },
  { id: "inventory", path: "/inventory", label: "3. Spare Parts Inventory" },
  { id: "forecasting", path: "/forecasting", label: "4. AI Demand Forecasting" },
  { id: "maintenance", path: "/maintenance", label: "5. Predictive Maintenance" },
  { id: "prioritization", path: "/prioritization", label: "6. Maintenance Prioritization" },
  { id: "reorder", path: "/reorder", label: "7. Reorder & Cost Optimizer" },
  { id: "whatif", path: "/whatif", label: "8. What-If & AI Assistant" },
  { id: "data", path: "/data", label: "9. Data Upload & TCS Brief" },
];

function pageIdFromPath(pathname) {
  const clean = (pathname || "/").replace(/\/+$/, "") || "/";
  const match = NAV_ITEMS.find((item) => item.path === clean || `/${item.id}` === clean);
  return match ? match.id : "dashboard";
}

export default function App() {
  const [activePage, setActivePage] = useState(() => pageIdFromPath(window.location.pathname));
  const [menuOpen, setMenuOpen] = useState(false);
  const [refreshTrigger, setRefreshTrigger] = useState(0);
  const [weeklyTechHours, setWeeklyTechHours] = useState(160);
  const [health, setHealth] = useState(null);
  const [healthError, setHealthError] = useState("");

  useEffect(() => {
    const onPopState = () => setActivePage(pageIdFromPath(window.location.pathname));
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

  useEffect(() => {
    let active = true;
    setHealthError("");
    apiGet("/api/health")
      .then((res) => {
        if (active) setHealth(res);
      })
      .catch((err) => {
        if (active) setHealthError(err.message || "Backend API unreachable");
      });
    return () => {
      active = false;
    };
  }, [refreshTrigger]);

  const bumpRefresh = () => setRefreshTrigger((n) => n + 1);

  const navigateTo = (item) => {
    setActivePage(item.id);
    setMenuOpen(false);
    if (window.location.pathname !== item.path) {
      window.history.pushState({}, "", item.path);
    }
  };

  return (
    <div className="app-shell">
      <div className="mobile-bar">
        <span style={{ fontWeight: 700 }}>AegisPlant AI</span>
        <button
          type="button"
          className="btn btn-secondary"
          style={{ padding: "6px 10px" }}
          onClick={() => setMenuOpen((o) => !o)}
        >
          <Menu size={18} />
        </button>
      </div>

      <aside className={`sidebar ${menuOpen ? "open" : ""}`}>
        <div className="sidebar-brand">
          <h2>
            <Settings size={20} /> AegisPlant AI
          </h2>
          <p>Manufacturing Spare Parts &amp; Maintenance Decision Platform</p>
        </div>

        <nav className="nav-list">
          {NAV_ITEMS.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`nav-btn ${activePage === item.id ? "active" : ""}`}
              onClick={() => navigateTo(item)}
            >
              {item.label}
            </button>
          ))}
        </nav>

        <div className="sidebar-meta">
          <div>
            <strong>Forecast Model:</strong>{" "}
            <code>{health?.best_demand_model || "Loading..."}</code>
          </div>
          <div>
            <strong>PM Classifier:</strong>{" "}
            <code>{health?.best_pm_model || "Loading..."}</code>
          </div>
          <div>
            <strong>DB Status:</strong>{" "}
            {health?.is_synthetic ? "Synthetic Simulation" : "Production CSV Mode"}
          </div>
          <button
            type="button"
            className="btn"
            style={{ marginTop: 8, justifyContent: "center" }}
            onClick={bumpRefresh}
          >
            <RefreshCw size={14} /> Refresh AI Models
          </button>
        </div>
      </aside>

      <main className="main-area">
        {healthError ? (
          <div className="error-banner">
            <strong>API Connection Warning:</strong> {healthError}
          </div>
        ) : null}

        {health?.is_synthetic ? (
          <div className="synth-banner">
            <strong>Simulated Manufacturing Data Notice:</strong> Active tables include realistic synthetic plant telemetry,
            work orders, and consumption data clearly tagged as simulated (<code>is_synthetic=1</code>). Upload real CSVs anytime in{" "}
            <strong>9. Data Upload &amp; TCS Brief</strong>.
          </div>
        ) : null}

        {activePage === "dashboard" ? <DashboardPage refreshTrigger={refreshTrigger} /> : null}
        {activePage === "machines" ? <MachinesPage refreshTrigger={refreshTrigger} onDataMutated={bumpRefresh} /> : null}
        {activePage === "inventory" ? <InventoryPage refreshTrigger={refreshTrigger} onDataMutated={bumpRefresh} /> : null}
        {activePage === "forecasting" ? <ForecastingPage refreshTrigger={refreshTrigger} /> : null}
        {activePage === "maintenance" ? <MaintenancePage refreshTrigger={refreshTrigger} /> : null}
        {activePage === "prioritization" ? (
          <PrioritizationPage
            refreshTrigger={refreshTrigger}
            weeklyTechHours={weeklyTechHours}
            onTechHoursChange={setWeeklyTechHours}
          />
        ) : null}
        {activePage === "reorder" ? <ReorderCostPage refreshTrigger={refreshTrigger} onDataMutated={bumpRefresh} /> : null}
        {activePage === "whatif" ? <WhatIfAssistantPage weeklyTechHours={weeklyTechHours} /> : null}
        {activePage === "data" ? <DataReportsPage refreshTrigger={refreshTrigger} onDataMutated={bumpRefresh} /> : null}
      </main>
    </div>
  );
}
