import { clearOnboardingProfile } from "./onboarding.js";
import { clearRoadmapHistory } from "./roadmapHistory.js";
import { clearRoadmapProgress } from "./roadmapProgress.js";

export function clearSavedStudentData() {
  clearOnboardingProfile();
  clearRoadmapHistory();
  clearRoadmapProgress();
}
