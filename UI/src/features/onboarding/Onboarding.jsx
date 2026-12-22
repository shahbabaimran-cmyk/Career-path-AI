import { useState } from "react";
import {
  getAssessmentQuestions,
  submitAssessment,
} from "../../services/agents";
import { saveOnboardingProfile } from "../../services/onboarding";
import "../../styles/agents.css";

const TRACKS = [
  {
    value: "web_development",
    label: "Web Development",
    roles: ["Frontend Developer", "Full Stack Developer"],
  },
  {
    value: "ml_ai_engineering",
    label: "ML/AI Engineering",
    roles: ["Machine Learning Engineer", "Data Scientist"],
  },
];

export default function Onboarding({ onComplete }) {
  const [step, setStep] = useState("career");
  const [track, setTrack] = useState(TRACKS[0].value);
  const [role, setRole] = useState(TRACKS[0].roles[0]);
  const [questions, setQuestions] = useState(null);
  const [answers, setAnswers] = useState({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const selectedTrack = TRACKS.find((item) => item.value === track);
  const allAnswered =
    questions &&
    questions.questions.every((question) => answers[question.question_id]);

  const handleTrackChange = (event) => {
    const nextTrack = TRACKS.find((item) => item.value === event.target.value);
    setTrack(nextTrack.value);
    setRole(nextTrack.roles[0]);
  };

  const handleContinue = async (event) => {
    event.preventDefault();
    setLoading(true);
    setError("");
    try {
      const result = await getAssessmentQuestions(track);
      setQuestions(result);
      setAnswers({});
      setStep("assessment");
    } catch (requestError) {
      setError(requestError.message || "Unable to load the skills check.");
    } finally {
      setLoading(false);
    }
  };

  const handleAssessmentSubmit = async (event) => {
    event.preventDefault();
    setLoading(true);
    setError("");
    try {
      const report = await submitAssessment({
        career_track: track,
        answers,
        market_snapshot_id: questions.market_snapshot_id,
      });
      const profile = saveOnboardingProfile({
        career_track: track,
        career_goal_title: role,
        assessment_id: report.assessment_id,
        market_snapshot_id: report.market_snapshot_id,
        skills: report.skills,
      });
      onComplete(profile);
    } catch (requestError) {
      setError(requestError.message || "Unable to save your skills check.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="agent-page onboarding-page">
      <header className="agent-header">
        <div>
          <p className="dashboard-kicker">YOUR CAREER STARTS HERE</p>
          <h1>Let’s find your next step.</h1>
          <p>
            Choose a direction. We will check current Pakistan job requirements,
            then use a short skills check to build a roadmap that fits your starting point.
          </p>
        </div>
      </header>

      {error && <p className="agent-error" role="alert">{error}</p>}

      {step === "career" && (
        <form className="agent-panel onboarding-panel" onSubmit={handleContinue}>
          <h2>Which career path interests you?</h2>
          <p className="agent-notice">
            This helps us choose relevant questions and market evidence. You can
            explore the other path later.
          </p>
          <div className="agent-controls">
            <label>
              Career path
              <select
                className="agent-select"
                value={track}
                onChange={handleTrackChange}
                disabled={loading}
              >
                {TRACKS.map((item) => (
                  <option key={item.value} value={item.value}>{item.label}</option>
                ))}
              </select>
            </label>
            <label>
              Target role
              <select
                className="agent-select"
                value={role}
                onChange={(event) => setRole(event.target.value)}
                disabled={loading}
              >
                {selectedTrack.roles.map((item) => (
                  <option key={item} value={item}>{item}</option>
                ))}
              </select>
            </label>
          </div>
          <button className="agent-button" type="submit" disabled={loading}>
            {loading ? "Checking Pakistan job requirements..." : "Continue to skills check"}
          </button>
        </form>
      )}

      {step === "assessment" && questions && (
        <form className="agent-panel onboarding-panel" onSubmit={handleAssessmentSubmit}>
          <h2>Your {selectedTrack.label} skills check</h2>
          <p className="agent-notice">
            This is a starting point, not an exam. Choose the answer that feels
            right; the result is an estimate, not a judgment.
          </p>
          <p className="agent-notice">
            These questions cover {questions.market_skill_ids.length} required
            market skills and their prerequisites.
          </p>
          <div className="agent-questions">
            {questions.questions.map((question) => (
              <fieldset className="agent-question" key={question.question_id}>
                <legend>{question.skill_name}: {question.prompt}</legend>
                {Object.entries(question.options).map(([key, text]) => (
                  <label className="agent-option" key={key}>
                    <input
                      type="radio"
                      name={question.question_id}
                      value={key}
                      checked={answers[question.question_id] === key}
                      onChange={() => setAnswers((current) => ({
                        ...current,
                        [question.question_id]: key,
                      }))}
                      disabled={loading}
                    />
                    {text}
                  </label>
                ))}
              </fieldset>
            ))}
          </div>
          <p className="agent-notice">{questions.limitations.join(" ")}</p>
          <div className="agent-controls">
            <button
              className="agent-secondary agent-button"
              type="button"
              onClick={() => setStep("career")}
              disabled={loading}
            >
              Back to career choice
            </button>
            <button className="agent-button" type="submit" disabled={!allAnswered || loading}>
              {loading ? "Saving your results..." : "Finish and build my roadmap"}
            </button>
          </div>
        </form>
      )}
    </main>
  );
}
