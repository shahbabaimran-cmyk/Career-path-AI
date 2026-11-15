import React, { useState } from "react";
import { generateRoadmapRequest, getErrorMessage } from "../../services/api";
import { SkillLevel } from "../../types/roadmap";
import { Icon } from "../../components/Icons";
import RoadmapResult from "./RoadmapResult";
import "../../styles/dashboard.css";

const QUICK_ROLES = [
  "Frontend Engineer",
  "Full Stack Developer",
  "AI & ML Engineer",
  "Data Scientist",
  "Cloud Solutions Architect",
  "DevOps Specialist",
];

const SKILL_SUGGESTIONS = [
  "Python",
  "JavaScript",
  "React",
  "SQL",
  "Docker",
  "AWS",
  "Git",
  "TypeScript",
];

const STUDY_PRESETS = [
  { label: "30 min", value: 30, weekly: "3.5 hrs/wk" },
  { label: "60 min", value: 60, weekly: "7 hrs/wk" },
  { label: "90 min", value: 90, weekly: "10.5 hrs/wk" },
  { label: "120 min", value: 120, weekly: "14 hrs/wk" },
];

export default function RoadmapGenerator({ onRoadmapGenerated }) {
  const [step, setStep] = useState("form");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [historyError, setHistoryError] = useState(null);
  const [roadmap, setRoadmap] = useState(null);
  const [savedRoadmapId, setSavedRoadmapId] = useState(null);

  const [formData, setFormData] = useState({
    career_goal: "",
    current_skills: "",
    current_skill_level: SkillLevel.BEGINNER,
    available_study_minutes_per_day: 60,
  });

  const handleInputChange = (e) => {
    const { name, value } = e.target;
    setFormData((prev) => ({
      ...prev,
      [name]:
        name === "available_study_minutes_per_day" ? parseInt(value, 10) || 0 : value,
    }));
  };

  const handleRoleSelect = (role) => {
    setFormData((prev) => ({ ...prev, career_goal: role }));
  };

  const handleSkillToggle = (skill) => {
    const current = formData.current_skills
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    if (!current.includes(skill)) {
      const updated = current.length > 0 ? `${formData.current_skills.trim()}, ${skill}` : skill;
      setFormData((prev) => ({ ...prev, current_skills: updated }));
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError(null);

    try {
      const payload = {
        career_goal: formData.career_goal.trim(),
        current_skills: formData.current_skills
          .split(",")
          .map((s) => s.trim())
          .filter((s) => s),
        current_skill_level: formData.current_skill_level,
        available_study_minutes_per_day: Number(formData.available_study_minutes_per_day) || 60,
      };

      const result = await generateRoadmapRequest(payload);
      setRoadmap(result);
      setStep("result");
      let progressId = result.roadmap_id || null;
      try {
        const savedId = onRoadmapGenerated?.(result);
        if (typeof savedId === "string" && savedId) {
          progressId = savedId;
        }
        setSavedRoadmapId(progressId);
        setHistoryError(null);
      } catch (historySaveError) {
        setSavedRoadmapId(progressId);
        setHistoryError(getErrorMessage(historySaveError));
      }
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  if (step === "result" && roadmap) {
    return (
      <RoadmapResult
        roadmap={roadmap}
        progressId={savedRoadmapId || roadmap.roadmap_id}
        onReset={() => setStep("form")}
        historyError={historyError}
      />
    );
  }

  const hoursPerWeek = ((formData.available_study_minutes_per_day * 7) / 60).toFixed(1);

  return (
    <div className="roadmap-generator-layout">
      <header className="studio-header">
        <h1 className="studio-title">Dynamic Roadmap Generator</h1>
        <p className="studio-subtitle">
          Tell us your target role, experience, and available study time to build a learning plan.
        </p>
      </header>

      <div className="studio-card-wrapper">
        <form onSubmit={handleSubmit} className="studio-form-card">
          {error && (
            <div className="studio-error-banner" role="alert">
              <span className="error-icon">⚠️</span>
              <div className="error-text">
                <strong>Generation Error:</strong> {error}
              </div>
            </div>
          )}

          <div className="form-section role-section">
            <div className="section-label-row">
              <span className="step-tag">01</span>
              <div>
                <h2 className="form-section-title">Target Career Role</h2>
                <p className="form-section-desc">What role are you aiming for?</p>
              </div>
            </div>

            <div className="field-group">
              <input
                id="career_goal"
                type="text"
                name="career_goal"
                className="studio-input"
                placeholder="e.g., Senior Frontend Engineer, ML Systems Engineer"
                value={formData.career_goal}
                onChange={handleInputChange}
                required
                disabled={loading}
              />

              <div className="quick-chips-wrap">
                <span className="chips-label">Quick select:</span>
                <div className="quick-chips">
                  {QUICK_ROLES.map((role) => (
                    <button
                      type="button"
                      key={role}
                      className={`chip-btn ${formData.career_goal === role ? "active" : ""}`}
                      onClick={() => handleRoleSelect(role)}
                      disabled={loading}
                    >
                      {role}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          </div>

          <div className="form-divider" />

          <div className="form-section experience-section">
            <div className="section-label-row">
              <span className="step-tag">02</span>
              <div>
                <h2 className="form-section-title">Experience & Current Skills</h2>
                <p className="form-section-desc">Add skills you already know to tailor the plan.</p>
              </div>
            </div>

            <div className="form-grid-2col">
              <div className="field-block">
                <label className="studio-label" htmlFor="current_skill_level">
                  Experience level
                </label>
                <div className="select-container">
                  <select
                    id="current_skill_level"
                    name="current_skill_level"
                    className="studio-select"
                    value={formData.current_skill_level}
                    onChange={handleInputChange}
                    disabled={loading}
                  >
                    <option value={SkillLevel.BEGINNER}>Beginner</option>
                    <option value={SkillLevel.INTERMEDIATE}>Intermediate</option>
                    <option value={SkillLevel.ADVANCED}>Advanced</option>
                  </select>
                </div>
              </div>

              <div className="field-block">
                <label className="studio-label" htmlFor="current_skills">
                  Current skills
                </label>
                <input
                  id="current_skills"
                  type="text"
                  name="current_skills"
                  className="studio-input"
                  placeholder="e.g., Python, React, PostgreSQL, Git"
                  value={formData.current_skills}
                  onChange={handleInputChange}
                  disabled={loading}
                />
              </div>
            </div>

            <div className="quick-chips-wrap">
              <span className="chips-label">Add common skills:</span>
              <div className="quick-chips">
                {SKILL_SUGGESTIONS.map((skill) => (
                  <button
                    type="button"
                    key={skill}
                    className="chip-btn chip-sm"
                    onClick={() => handleSkillToggle(skill)}
                    disabled={loading}
                  >
                    + {skill}
                  </button>
                ))}
              </div>
            </div>
          </div>

          <div className="form-divider" />

          <div className="form-section study-section">
            <div className="section-label-row">
              <span className="step-tag">03</span>
              <div>
                <h2 className="form-section-title">Study time</h2>
                <p className="form-section-desc">Choose how much time you can study on a typical day.</p>
              </div>
            </div>

            <div className="study-budget-container">
              <div className="study-presets-grid">
                {STUDY_PRESETS.map((preset) => (
                  <button
                    type="button"
                    key={preset.value}
                    className={`preset-card ${
                      formData.available_study_minutes_per_day === preset.value ? "active" : ""
                    }`}
                    onClick={() =>
                      setFormData((prev) => ({
                        ...prev,
                        available_study_minutes_per_day: preset.value,
                      }))
                    }
                    disabled={loading}
                  >
                    <span className="preset-time">{preset.label}</span>
                    <span className="preset-sub">{preset.weekly}</span>
                  </button>
                ))}
              </div>

              <div className="study-custom-row">
                <div className="field-block">
                  <label className="studio-label" htmlFor="available_study_minutes_per_day">
                    Minutes per day
                  </label>
                  <input
                    id="available_study_minutes_per_day"
                    type="number"
                    name="available_study_minutes_per_day"
                    className="studio-input"
                    min="1"
                    max="1440"
                    value={formData.available_study_minutes_per_day}
                    onChange={handleInputChange}
                    disabled={loading}
                    required
                  />
                </div>
                <div className="study-calc-pill">
                  <Icon name="clock" size={16} className="text-accent" />
                  <span>
                    Equates to <strong>{hoursPerWeek} hours/week</strong> of focused study.
                  </span>
                </div>
              </div>
            </div>
          </div>

          <div className="studio-footer-actions">
            <button
              type="submit"
              className="btn-studio-submit"
              disabled={loading || !formData.career_goal.trim()}
            >
              {loading ? (
                <>
                  <span className="studio-spinner" />
                  <span>Generating roadmap...</span>
                </>
              ) : (
                <>
                  <Icon name="map" size={16} />
                  <span>Generate roadmap</span>
                  <Icon name="arrowRight" size={16} />
                </>
              )}
            </button>
            <p className="engine-guarantee">
              Plans include estimated time and practice projects.
            </p>
          </div>
        </form>
      </div>
    </div>
  );
}
