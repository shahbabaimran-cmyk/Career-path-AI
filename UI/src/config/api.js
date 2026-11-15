export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

export const ROADMAP_ENDPOINT = `${API_BASE_URL}/roadmap/generate`;

export const ENV = {
  NODE_ENV: import.meta.env.MODE,
  API_BASE_URL: API_BASE_URL,
  ROADMAP_ENDPOINT: ROADMAP_ENDPOINT,
};
