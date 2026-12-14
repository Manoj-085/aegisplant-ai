const API_BASE = import.meta.env.VITE_API_BASE_URL || "";

async function handleResponse(res) {
  const contentType = res.headers.get("content-type") || "";
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      if (contentType.includes("application/json")) {
        const err = await res.json();
        detail = err.detail || JSON.stringify(err);
      } else {
        detail = await res.text();
      }
    } catch {
      // ignore parse fallback
    }
    throw new Error(detail);
  }
  if (contentType.includes("application/json")) {
    return res.json();
  }
  return res.text();
}

export async function apiGet(path) {
  const res = await fetch(`${API_BASE}${path}`);
  return handleResponse(res);
}

export async function apiPost(path, body = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return handleResponse(res);
}

export async function apiUploadCsv(tableName, file) {
  const formData = new FormData();
  formData.append("file", file);
  const res = await fetch(`${API_BASE}/api/data/upload/${encodeURIComponent(tableName)}`, {
    method: "POST",
    body: formData,
  });
  return handleResponse(res);
}

export function getDownloadUrl(path) {
  return `${API_BASE}${path}`;
}
