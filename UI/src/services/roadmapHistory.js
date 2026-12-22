const STORAGE_KEY = "careerpath-ai:roadmap-history";

export function loadRoadmapHistory() {
  let storedHistory;
  try {
    storedHistory = window.localStorage.getItem(STORAGE_KEY);
  } catch (error) {
    console.error("Could not access saved roadmap history.", error);
    return [];
  }

  if (!storedHistory) return [];

  try {
    const history = JSON.parse(storedHistory);
    if (!Array.isArray(history)) {
      throw new Error("Roadmap history must be a list.");
    }

    return history.filter(
      (entry) =>
        entry &&
        typeof entry.id === "string" &&
        entry.roadmap &&
        typeof entry.roadmap === "object",
    );
  } catch (error) {
    console.error("Could not read saved roadmap history.", error);
    return [];
  }
}

export function saveRoadmapHistory(roadmap) {
  const history = loadRoadmapHistory();
  const id = String(
    roadmap.roadmap_id || `${Date.now()}-${Math.random().toString(36).slice(2)}`,
  );
  const entry = {
    id,
    generated_at: roadmap.generated_at || new Date().toISOString(),
    career_goal_title: roadmap.career_goal_title || roadmap.career_goal || "Career roadmap",
    roadmap,
  };
  const updatedHistory = [entry, ...history.filter((item) => item.id !== id)];

  window.localStorage.setItem(STORAGE_KEY, JSON.stringify(updatedHistory));
  return updatedHistory;
}

export function clearRoadmapHistory() {
  window.localStorage.removeItem(STORAGE_KEY);
}
