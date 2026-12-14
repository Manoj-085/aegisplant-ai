import React from "react";

export default function StatusBadge({ label }) {
  const norm = String(label || "").toLowerCase();
  let cls = "badge badge-muted";
  if (norm.includes("critical") || norm.includes("stockout") || norm.includes("blocked")) {
    cls = "badge badge-critical";
  } else if (norm.includes("high") || norm.includes("low stock") || norm.includes("deferred")) {
    cls = "badge badge-high";
  } else if (norm.includes("medium") || norm.includes("overstock") || norm.includes("pending")) {
    cls = "badge badge-medium";
  } else if (norm.includes("low") || norm.includes("healthy") || norm.includes("ready") || norm.includes("accepted") || norm.includes("scheduled")) {
    cls = "badge badge-low";
  } else if (norm.includes("modified")) {
    cls = "badge badge-info";
  }
  return <span className={cls}>{label}</span>;
}
