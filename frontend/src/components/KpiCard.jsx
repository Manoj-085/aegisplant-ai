import React from "react";

export default function KpiCard({ title, value, subtitle, variant = "default" }) {
  const cls = ["kpi-card", variant !== "default" ? variant : ""].filter(Boolean).join(" ");
  return (
    <div className={cls}>
      <div className="kpi-title">{title}</div>
      <div className="kpi-value">{value}</div>
      {subtitle ? <div className="kpi-sub">{subtitle}</div> : null}
    </div>
  );
}
