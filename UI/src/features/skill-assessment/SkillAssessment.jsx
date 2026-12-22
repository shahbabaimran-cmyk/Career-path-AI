import { useEffect, useState } from "react";
import { generateAgentRoadmap, getAssessmentQuestions, submitAssessment } from "../../services/agents";
import "../../styles/agents.css";

const TRACKS = [
  { value: "web_development", label: "Web Development" },
  { value: "ml_ai_engineering", label: "ML/AI Engineering" },
];

export default function SkillAssessment() {
  const [track, setTrack] = useState(TRACKS[0].value);
  const [questions, setQuestions] = useState(null);
  const [answers, setAnswers] = useState({});
  const [assessment, setAssessment] = useState(null);
  const [roadmapResult, setRoadmapResult] = useState(null);
  const [studyMinutes, setStudyMinutes] = useState(60);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setQuestions(null);
    setAnswers({});
    setAssessment(null);
    setRoadmapResult(null);
    setError("");
    getAssessmentQuestions(track)
      .then((result) => {
        if (active) setQuestions(result);
      })
      .catch((requestError) => {
        if (active) setError(requestError.message || "Unable to load assessment questions.");
      });
    return () => { active = false; };
  }, [track]);

  const handleAssessmentSubmit = async (event) => {
    event.preventDefault();
    setLoading(true);
    setError("");
    try {
      const result = await submitAssessment({
        career_track: track,
        answers,
        market_snapshot_id: questions.market_snapshot_id,
      });
      setAssessment(result);
    } catch (requestError) {
      setError(requestError.message || "Unable to submit your assessment.");
    } finally {
      setLoading(false);
    }
  };

  const handleRoadmap = async () => {
    if (!assessment) return;
    setLoading(true);
    setError("");
    try {
      const result = await generateAgentRoadmap({
        assessment_id: assessment.assessment_id,
        career_track: track,
        available_study_minutes_per_day: Number(studyMinutes),
      });
      setRoadmapResult(result);
    } catch (requestError) {
      setError(requestError.message || "Unable to build a market-aligned roadmap.");
    } finally {
      setLoading(false);
    }
  };

  const allAnswered = questions && questions.questions.every((question) => answers[question.question_id]);

  return (
    <main className="agent-page">
      <header className="agent-header">
        <div>
          <h1>Skill Assessment</h1>
          <p>Answer a short technical quiz, review skill-level estimates, and combine them with live market evidence.</p>
        </div>
      </header>

      <section className="agent-panel">
        <div className="agent-controls">
          <label>
            Career track
            <select className="agent-select" value={track} disabled={loading} onChange={(event) => setTrack(event.target.value)}>
              {TRACKS.map((item) => (
                <option key={item.value} value={item.value}>{item.label}</option>
              ))}
            </select>
          </label>
        </div>
        {error && <p className="agent-error" role="alert">{error}</p>}
      </section>

      {!assessment && questions && (
        <form className="agent-panel" onSubmit={handleAssessmentSubmit}>
          <p className="agent-notice">
            Questions cover {questions.market_skill_ids.length} required market
            skills and their prerequisites.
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
                      onChange={() => setAnswers((current) => ({ ...current, [question.question_id]: key }))}
                      disabled={loading}
                    />
                    {text}
                  </label>
                ))}
              </fieldset>
            ))}
          </div>
          <p className="agent-notice">{questions.limitations.join(" ")}</p>
          <button className="agent-button" type="submit" disabled={!allAnswered || loading}>
            {loading ? "Scoring..." : "Submit assessment"}
          </button>
        </form>
      )}

      {assessment && (
        <section className="agent-panel">
          <h2>Your assessment snapshot</h2>
          <p className="agent-notice">{assessment.limitations.join(" ")}</p>
          <div className="agent-skill-list">
            {assessment.skills.map((skill) => (
              <article className="agent-skill-card" key={skill.skill_id}>
                <div className="agent-skill-title">
                  <h3>{skill.skill_name}</h3>
                  <span className="agent-badge">{skill.assessed_level}</span>
                </div>
                <p>{skill.correct_answers} of {skill.question_count} correct · {Math.round(skill.confidence * 100)}% confidence</p>
              </article>
            ))}
          </div>
          <div className="agent-controls" style={{ marginTop: 18 }}>
            <label>
              Study minutes per day
              <input
                className="agent-number"
                type="number"
                min="1"
                max="1440"
                value={studyMinutes}
                onChange={(event) => setStudyMinutes(event.target.value)}
                disabled={loading}
              />
            </label>
            <button type="button" className="agent-button" disabled={loading} onClick={handleRoadmap}>
              {loading ? "Checking market and building roadmap..." : "Build my market-aligned roadmap"}
            </button>
          </div>
        </section>
      )}

      {roadmapResult && (
        <>
          <section className="agent-panel">
            <h2>Roadmap for {roadmapResult.roadmap.career_goal_title}</h2>
            <p className="agent-notice">{roadmapResult.prioritization_note}</p>
            <p>Market snapshot: {roadmapResult.market_profile.snapshot_id} · {roadmapResult.market_profile.dataset_size} relevant postings · collected {new Date(roadmapResult.market_profile.collected_at).toLocaleString()}</p>
            {roadmapResult.roadmap.phases.map((phase) => (
              <article className="agent-phase" key={phase.phase_id}>
                <h3>{phase.title}</h3>
                <p>Estimated duration: {phase.estimated_duration_days} days</p>
                {phase.skills.map((skill) => (
                  <div key={skill.skill_id}>
                    <h4>{skill.name}</h4>
                    <ul>{skill.topics.map((topic) => <li key={topic}>{topic}</li>)}</ul>
                  </div>
                ))}
                {phase.portfolio_tasks.map((task) => (
                  <p key={task.title}><strong>{task.title}:</strong> {task.description}</p>
                ))}
              </article>
            ))}
          </section>
          <section className="agent-panel">
            <h2>Evidence used</h2>
            {roadmapResult.market_profile.skills
              .filter((skill) => roadmapResult.prioritized_skills.includes(skill.name))
              .map((skill) => (
                <p key={skill.skill_id}>
                  <strong>{skill.name}</strong> — {skill.postings_mentioning}/{skill.relevant_postings} sample postings
                  {skill.evidence.map((evidence) => (
                    <span key={evidence.url}> · <a href={evidence.url} target="_blank" rel="noreferrer">{evidence.title}</a></span>
                  ))}
                </p>
              ))}
          </section>
        </>
      )}
    </main>
  );
}
