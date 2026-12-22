const STORAGE_KEY = "careerpath-ai:onboarding";

const CAREER_TRACKS = new Set(["web_development", "ml_ai_engineering"]);

export function loadOnboardingProfile() {
  let storedProfile;
  try {
    storedProfile = window.localStorage.getItem(STORAGE_KEY);
  } catch (error) {
    console.error("Could not access saved onboarding profile.", error);
    return null;
  }
  if (!storedProfile) return null;

  try {
    const profile = JSON.parse(storedProfile);
    if (
      profile &&
      CAREER_TRACKS.has(profile.career_track) &&
      typeof profile.assessment_id === "string" &&
      typeof profile.career_goal_title === "string"
    ) {
      return profile;
    }
    throw new Error("Saved onboarding profile is incomplete.");
  } catch (error) {
    console.error("Could not read saved onboarding profile.", error);
    return null;
  }
}

export function saveOnboardingProfile(profile) {
  window.localStorage.setItem(STORAGE_KEY, JSON.stringify(profile));
  return profile;
}

export function clearOnboardingProfile() {
  window.localStorage.removeItem(STORAGE_KEY);
}
