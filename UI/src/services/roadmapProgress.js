const STORAGE_KEY = "careerpath-ai:roadmap-progress";

function readProgressStore() {
  let serialized;
  try {
    serialized = window.localStorage.getItem(STORAGE_KEY);
  } catch (error) {
    throw new Error(`Could not access saved roadmap progress: ${error.message}`);
  }

  if (!serialized) return {};

  let progress;
  try {
    progress = JSON.parse(serialized);
  } catch (error) {
    throw new Error(`Could not read saved roadmap progress: ${error.message}`);
  }

  if (!progress || typeof progress !== "object" || Array.isArray(progress)) {
    throw new Error("Saved roadmap progress has an invalid format.");
  }

  for (const [roadmapId, phaseIds] of Object.entries(progress)) {
    if (!roadmapId || !Array.isArray(phaseIds) || phaseIds.some((id) => typeof id !== "string")) {
      throw new Error("Saved roadmap progress has an invalid format.");
    }
  }

  return progress;
}

export function getPhaseProgressId(phase, index) {
  return String(phase.phase_id || phase.order || index + 1);
}

export function loadRoadmapProgress(roadmapId) {
  if (!roadmapId) return [];
  return readProgressStore()[roadmapId] || [];
}

export function saveRoadmapProgress(roadmapId, completedPhaseIds) {
  if (!roadmapId) {
    throw new Error("This roadmap is missing an ID, so progress cannot be saved.");
  }
  if (!Array.isArray(completedPhaseIds) || completedPhaseIds.some((id) => typeof id !== "string")) {
    throw new Error("Roadmap progress must contain valid phase IDs.");
  }

  const progress = readProgressStore();
  progress[roadmapId] = [...new Set(completedPhaseIds)];

  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(progress));
  } catch (error) {
    throw new Error(`Could not save roadmap progress: ${error.message}`);
  }
}

export function clearRoadmapProgress() {
  window.localStorage.removeItem(STORAGE_KEY);
}
