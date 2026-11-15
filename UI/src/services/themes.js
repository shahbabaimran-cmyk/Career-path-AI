export const APP_THEMES = [
  { id: "black", label: "Black", description: "Near-black with restrained silver accents", swatches: ["#0e0f11", "#1a1b1f", "#c3c6cd"] },
  { id: "dark-grey", label: "Dark Grey", description: "Graphite surfaces with cool grey accents", swatches: ["#222428", "#303238", "#bac2ce"] },
  { id: "yellowish", label: "Yellowish", description: "Warm charcoal with muted ochre accents", swatches: ["#1b1913", "#2a261b", "#d5b35f"] },
  { id: "silver-gold", label: "Black & Silver Gold", description: "Black surfaces with silver and gold accents", swatches: ["#111214", "#242528", "#d0b46a"] },
  { id: "midnight-ocean", label: "Midnight Ocean", description: "Deep blue with crisp ice and teal accents", swatches: ["#0d1622", "#18283a", "#75c9d0"] },
  { id: "evergreen", label: "Evergreen", description: "Forest shadow with soft jade highlights", swatches: ["#101a17", "#1c2a24", "#91c5a5"] },
];

const STORAGE_KEY = "careerpath-ai:theme";
const DEFAULT_THEME = APP_THEMES[0].id;

export function loadTheme() {
  try {
    const savedTheme = window.localStorage.getItem(STORAGE_KEY);
    const theme = APP_THEMES.some((option) => option.id === savedTheme)
      ? savedTheme
      : DEFAULT_THEME;
    document.documentElement.dataset.theme = theme;
    return theme;
  } catch (error) {
    console.error("Could not load the saved theme.", error);
    document.documentElement.dataset.theme = DEFAULT_THEME;
    return DEFAULT_THEME;
  }
}

export function saveTheme(theme) {
  if (!APP_THEMES.some((option) => option.id === theme)) {
    throw new Error(`Unknown theme: ${theme}`);
  }

  document.documentElement.dataset.theme = theme;
  try {
    window.localStorage.setItem(STORAGE_KEY, theme);
  } catch (error) {
    console.error("Could not save the selected theme.", error);
    throw new Error("Theme applied for this session, but could not be saved.");
  }
}
