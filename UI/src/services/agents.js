import { API_BASE_URL } from "../config/api";

async function request(path, options = {}) {
  const isFormData =
    typeof FormData !== "undefined" && options.body instanceof FormData;
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers: {
      ...(isFormData ? {} : { "Content-Type": "application/json" }),
      ...options.headers,
    },
  });
  let payload;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }
  if (!response.ok) {
    const detail = payload?.detail;
    throw new Error(typeof detail === "string" ? detail : `Request failed (${response.status}).`);
  }
  return payload;
}

export function refreshMarketProfile(track) {
  return request(`/api/agents/market/${track}/refresh`, { method: "POST" });
}

export function refreshMarketDataset(windowDays = 90) {
  return request(
    `/api/agents/market-dataset/refresh?window_days=${encodeURIComponent(windowDays)}`,
    { method: "POST" },
  );
}

export function getMarketProfile(track) {
  return request(`/api/agents/market/${track}`);
}

export function getLatestMarketDataset() {
  return request("/api/agents/market-dataset/latest");
}

export function refreshAllMarketProfiles() {
  return request("/api/agents/market/refresh-all", { method: "POST" });
}

export function getAssessmentQuestions(track) {
  return request(`/api/agents/assessment/${track}/questions`);
}

export function submitAssessment(payload) {
  return request("/api/agents/assessment", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function generateAgentRoadmap(payload) {
  return request("/api/agents/roadmap", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getLearningResources(track, assessmentId) {
  const query = assessmentId
    ? `?assessment_id=${encodeURIComponent(assessmentId)}`
    : "";
  return request(`/api/agents/learning-resources/${track}${query}`);
}

export function runVideoAgent(track, allowDownload) {
  return request(`/api/agents/video-agent/${track}/run?allow_download=${allowDownload}`, { method: "POST" });
}

export function getVideoSkills(track) {
  return request(`/api/agents/video-agent/${track}`);
}

export function getPublicTranscript(url) {
  return request(`/api/agents/video-transcript?url=${encodeURIComponent(url)}`);
}

export function getVideoTranscript(track, videoId) {
  return request(
    `/api/agents/learning-resources/${track}/${encodeURIComponent(videoId)}/transcript`,
  );
}

export function transcribeAuthorizedMedia(track, videoId, file) {
  const body = new FormData();
  body.append("media", file);
  body.append("authorized", "true");
  return request(
    `/api/agents/learning-resources/${track}/${encodeURIComponent(videoId)}/transcribe`,
    { method: "POST", body },
  );
}
