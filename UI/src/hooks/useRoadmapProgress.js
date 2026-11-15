import { useEffect, useState } from "react";
import { loadRoadmapProgress, saveRoadmapProgress } from "../services/roadmapProgress";

export default function useRoadmapProgress(roadmapId) {
  const [completedPhaseIds, setCompletedPhaseIds] = useState([]);
  const [progressError, setProgressError] = useState("");

  useEffect(() => {
    if (!roadmapId) {
      setCompletedPhaseIds([]);
      setProgressError("");
      return;
    }

    try {
      setCompletedPhaseIds(loadRoadmapProgress(roadmapId));
      setProgressError("");
    } catch (error) {
      setCompletedPhaseIds([]);
      setProgressError(error.message || "Could not load roadmap progress.");
    }
  }, [roadmapId]);

  const togglePhase = (phaseId) => {
    if (!roadmapId) {
      setProgressError("This roadmap is missing an ID, so progress cannot be saved.");
      return;
    }

    const nextPhaseIds = completedPhaseIds.includes(phaseId)
      ? completedPhaseIds.filter((id) => id !== phaseId)
      : [...completedPhaseIds, phaseId];

    try {
      saveRoadmapProgress(roadmapId, nextPhaseIds);
      setCompletedPhaseIds(nextPhaseIds);
      setProgressError("");
    } catch (error) {
      setProgressError(error.message || "Could not save roadmap progress.");
    }
  };

  return { completedPhaseIds, progressError, togglePhase };
}
