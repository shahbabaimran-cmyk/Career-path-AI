import { useState } from "react";
import { APP_THEMES } from "../../services/themes";
import "../../styles/components.css";
import "../../styles/settings.css";

export default function Settings({ theme = "black", onThemeChange }) {
  const [themeError, setThemeError] = useState("");

  const selectTheme = (nextTheme) => {
    try {
      onThemeChange?.(nextTheme);
      setThemeError("");
    } catch (error) {
      setThemeError(error.message || "Could not save the selected theme.");
    }
  };

  return (
    <div className="settings-layout">
      <header className="studio-header">
        <h1 className="studio-title">Appearance</h1>
        <p className="studio-subtitle">
          Choose a workspace theme. Changes apply immediately and are saved on this device.
        </p>
      </header>

      <section className="settings-card-glass theme-settings-card" aria-labelledby="theme-heading">
        <div className="settings-card-header">
          <h2 className="settings-section-title" id="theme-heading">Color theme</h2>
        </div>
        <div className="theme-options" role="radiogroup" aria-label="Workspace theme">
          {APP_THEMES.map((option) => (
            <button
              className={`theme-option ${theme === option.id ? "selected" : ""}`}
              key={option.id}
              type="button"
              role="radio"
              aria-checked={theme === option.id}
              onClick={() => selectTheme(option.id)}
            >
              <span className="theme-swatch-row" aria-hidden="true">
                {option.swatches.map((color) => (
                  <span className="theme-swatch" key={color} style={{ backgroundColor: color }} />
                ))}
              </span>
              <span className="theme-option-copy">
                <strong>{option.label}</strong>
                <span>{option.description}</span>
              </span>
              <span className="theme-selected-mark" aria-hidden="true">
                {theme === option.id ? "✓" : ""}
              </span>
            </button>
          ))}
        </div>
        {themeError && <p className="theme-save-error" role="alert">{themeError}</p>}
      </section>
    </div>
  );
}
