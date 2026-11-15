import { ROADMAP_ENDPOINT } from "../config/api";

export function getErrorMessage(err) {
  if (err?.name === "TypeError") return "Network error — unable to reach the backend.";
  if (!err?.message) return "Unexpected error.";
  return err.message;
}

async function postJson(endpoint, payload, signal) {
  const res = await fetch(endpoint, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    signal,
  });
  let data;
  try {
    data = await res.json();
  } catch {
    data = null;
  }
  if (!res.ok) {
    const message =
      (data && (data.detail || data.error)) || `HTTP ${res.status}`;
    throw new Error(typeof message === "string" ? message : "Backend returned an error.");
  }
  return data;
}

export async function generateRoadmapRequest(payload) {
  return postJson(ROADMAP_ENDPOINT, payload);
}
