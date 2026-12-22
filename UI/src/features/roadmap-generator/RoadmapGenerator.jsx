import { useState } from "react";
import { generateAgentRoadmap } from "../../services/agents";
import { getErrorMessage } from "../../services/api";
import { rememberMarket } from "../../components/RoadmapUpdate";
import "../../styles/neon.css";
import RoadmapResult from "./RoadmapResult";
import "../../styles/agents.css";
import "../../styles/dashboard.css";

const STUDY_PRESETS = [
  { label: "30 min", value: 30, weekly: "3.5 hrs/wk" },
  { label: "60 min", value: 60, weekly: "7 hrs/wk" },
  { label: "90 min", value: 90, weekly: "10.5 hrs/wk" },
  { label: "120 min", value: 120, weekly: "14 hrs/wk" },
];

export default function RoadmapGenerator({ onboardingProfile, onRoadmapGenerated }) {
  const [studyMinutes, setStudyMinutes] = useState(60);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [historyError, setHistoryError] = useState("");
  const [roadmap, setRoadmap] = useState(null);
  const [prioritizationNote, setPrioritizationNote] = useState("");
  const [progressId, setProgressId] = useState(null);

  const handleGenerate = async (event) => {
    event.preventDefault();
    setLoading(true);
    setError("");
    try {
      const result = await generateAgentRoadmap({
        assessment_id: onboardingProfile.assessment_id,
        career_track: onboardingProfile.career_track,
        career_goal_title: onboardingProfile.career_goal_title,
        available_study_minutes_per_day: Number(studyMinutes),
      });
      setRoadmap(result.roadmap);
      rememberMarket(onboardingProfile.career_track, Number(studyMinutes)).catch(() => {});
      setPrioritizationNote(result.prioritization_note);
      try {
        const savedId = onRoadmapGenerated?.(result.roadmap);
        setProgressId(typeof savedId === "string" ? savedId : result.roadmap.roadmap_id);
        setHistoryError("");
      } catch (saveError) {
        setProgressId(result.roadmap.roadmap_id);
        setHistoryError(getErrorMessage(saveError));
      }
    } catch (requestError) {
      setError(getErrorMessage(requestError));
    } finally {
      setLoading(false);
    }
  };

  if (roadmap) {
    return (
      <RoadmapResult
        roadmap={roadmap}
        prioritizationNote={prioritizationNote}
        progressId={progressId || roadmap.roadmap_id}
        historyError={historyError}
        onReset={() => {
          setRoadmap(null);
          setPrioritizationNote("");
        }}
        onResetLabel="Adjust study time"
      />
    );
  }

  const hoursPerWeek = ((studyMinutes * 7) / 60).toFixed(1);

  return (
    <main className="agent-page roadmap-agent-page">
      <header className="agent-header">
        <div>
          <p className="dashboard-kicker">YOUR FIRST ROADMAP</p>
          <h1>{onboardingProfile.career_goal_title}</h1>
          <p>
            We will combine your initial skills check with fresh Pakistan job
            evidence to prioritize the next skills and projects.
          </p>
        </div>
      </header>

      <form className="agent-panel" onSubmit={handleGenerate}>
        <h2>How much time can you study each day?</h2>
        <p className="agent-notice">
          Your market snapshot is reused while it is fresh. You can manually
          refresh Pakistan job and learning-video data from the dashboard.
        </p>
        {error && <p className="agent-error" role="alert">{error}</p>}
        <div className="onboarding-study-options">
          {STUDY_PRESETS.map((preset) => (
            <label
              className={`onboarding-study-option ${studyMinutes === preset.value ? "selected" : ""}`}
              key={preset.value}
            >
              <input
                type="radio"
                name="studyMinutes"
                value={preset.value}
                checked={studyMinutes === preset.value}
                onChange={() => setStudyMinutes(preset.value)}
                disabled={loading}
              />
              <strong>{preset.label}</strong>
              <span>{preset.weekly}</span>
            </label>
          ))}
        </div>
        <p className="agent-notice">That is about {hoursPerWeek} hours per week.</p>
        <button className="agent-button" type="submit" disabled={loading}>
          {loading ? "Checking market and building your roadmap..." : "Build my roadmap"}
        </button>
      </form>
    </main>
  );
}
