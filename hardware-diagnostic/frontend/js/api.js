/**
 * API client — wraps all backend calls.
 * All functions return plain objects (already parsed JSON).
 */

const API_BASE = "http://localhost:8000/api";

async function apiGet(path, params = {}) {
  const url = new URL(API_BASE + path);
  Object.entries(params).forEach(([k, v]) => url.searchParams.set(k, v));
  const res = await fetch(url.toString());
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || `HTTP ${res.status}`);
  }
  return res.json();
}

async function apiPost(path, body = {}) {
  const res = await fetch(API_BASE + path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || `HTTP ${res.status}`);
  }
  return res.json();
}

const Api = {
  snapshot:  ()             => apiGet("/snapshot"),
  thermals:  ()             => apiGet("/thermals"),
  analyze:   (body)         => apiPost("/analyze", body),
  syncStatus:()             => apiGet("/db/sync-status"),
  seedDB:    ()             => apiPost("/db/seed"),

  exportUrl: (fmt = "pdf")  => `${API_BASE}/export/${fmt}?format=${fmt}`,
};
