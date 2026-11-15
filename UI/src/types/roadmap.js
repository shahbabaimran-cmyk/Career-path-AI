export const SkillLevel = {
  BEGINNER: "beginner",
  INTERMEDIATE: "intermediate",
  ADVANCED: "advanced",
};

export const evidenceSourceLabel = {
  assessment: "Assessment",
  project: "Project",
  self_reported: "Self-reported",
};

export function toSkillLevel(value) {
  const v = String(value || "");
  return v === SkillLevel.BEGINNER || v === SkillLevel.INTERMEDIATE || v === SkillLevel.ADVANCED ? v : null;
}

export function firstWordOfTitle(title) {
  if (!title) return "";
  const m = /^([A-Za-z]+)\b/.exec(String(title).trim());
  return m ? m[1].toUpperCase() + "." : String(title).trim();
}

export function formatRelativeDate(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  const diff = Date.now() - d.getTime();
  const sec = Math.max(0, Math.round(diff / 1000));
  if (sec < 60) return "Just now";
  const min = Math.floor(sec / 60);
  if (min < 60) return `${min}m ago`;
  const hr = Math.floor(min / 60);
  if (hr < 24) return `${hr}h ago`;
  return `${Math.floor(hr / 24)}d ago`;
}
