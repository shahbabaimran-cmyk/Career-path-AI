import { Link } from "react-router-dom";
import PhaseProgressButton from "../../components/PhaseProgressButton";
import useRoadmapProgress from "../../hooks/useRoadmapProgress";
import { getPhaseProgressId } from "../../services/roadmapProgress";
import "../../styles/roadmapProgress.css";

function RoadmapProgressEntry({ entry }) {
  const phases = Array.isArray(entry.roadmap?.phases) ? entry.roadmap.phases : [];
  const { completedPhaseIds, progressError, togglePhase } = useRoadmapProgress(entry.id);
  const completed = new Set(completedPhaseIds);
  const completedCount = phases.filter((phase, index) =>
    completed.has(getPhaseProgressId(phase, index)),
  ).length;
  const percent = phases.length ? Math.round((completedCount / phases.length) * 100) : 0;
  const jobReady = phases.length > 0 && completedCount === phases.length;

  return (
    <article className="roadmap-progress-entry">
      <header className="roadmap-progress-entry-header">
        <div>
          <p className="dashboard-section-kicker">CAREER JOURNEY</p>
          <h2>{entry.career_goal_title || entry.roadmap?.career_goal_title || "Career roadmap"}</h2>
        </div>
        <span className={`roadmap-progress-status ${jobReady ? "reached" : ""}`}>
          {jobReady ? "Job ready" : `${percent}% complete`}
        </span>
      </header>

      <div
        className="roadmap-progress-meter"
        role="progressbar"
        aria-label={`Progress toward job ready for ${entry.career_goal_title || "this role"}`}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={percent}
        aria-valuetext={`${completedCount} of ${phases.length} phases complete`}
      >
        <span style={{ width: `${percent}%` }} />
      </div>

      {progressError && <p className="roadmap-progress-error" role="alert">{progressError}</p>}

      {phases.length ? (
        <ol className="roadmap-progress-phases">
          {phases.map((phase, index) => {
            const phaseId = getPhaseProgressId(phase, index);
            const isComplete = completed.has(phaseId);

            return (
              <li className={isComplete ? "complete" : ""} key={phase.phase_id || phaseId}>
                <span className="roadmap-progress-phase-number">{String(index + 1).padStart(2, "0")}</span>
                <div className="roadmap-progress-phase-copy">
                  <strong>{phase.title || `Phase ${index + 1}`}</strong>
                  <span>{phase.estimated_duration_days ? `About ${phase.estimated_duration_days} days` : "Roadmap milestone"}</span>
                </div>
                <PhaseProgressButton
                  completed={isComplete}
                  phaseTitle={phase.title || `Phase ${index + 1}`}
                  onClick={() => togglePhase(phaseId)}
                />
              </li>
            );
          })}
        </ol>
      ) : (
        <p className="roadmap-progress-empty">This roadmap does not contain any phases to track.</p>
      )}
    </article>
  );
}

export default function ProgressTracking({ history = [] }) {
  return (
    <section className="roadmap-progress-page">
      <header className="roadmap-progress-page-header">
        <p className="dashboard-section-kicker">YOUR NEXT MILESTONE</p>
        <h1>Progress Tracking</h1>
        <p>Mark roadmap phases complete and watch your path move toward job ready.</p>
      </header>

      {history.length ? (
        <div className="roadmap-progress-list">
          {history.map((entry) => (
            <RoadmapProgressEntry entry={entry} key={entry.id} />
          ))}
        </div>
      ) : (
        <div className="roadmap-progress-empty-state">
          <h2>Your journey starts with a roadmap</h2>
          <p>Choose a target role to create your milestones and begin tracking progress.</p>
          <Link to="/roadmap" className="dashboard-primary-action">
            Build your roadmap
            <span aria-hidden="true">→</span>
          </Link>
        </div>
      )}
    </section>
  );
}
