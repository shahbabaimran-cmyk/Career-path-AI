import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import MarketRefreshButton from "../../components/MarketRefreshButton";
import useRoadmapProgress from "../../hooks/useRoadmapProgress";
import { getPhaseProgressId } from "../../services/roadmapProgress";
import { getLatestMarketDataset } from "../../services/agents";
import { loadOnboardingProfile } from "../../services/onboarding";
import RoadmapUpdate from "../../components/RoadmapUpdate";
import "../../styles/neon.css";

function Bars({ rows }) {
  return rows.map((row) => (
    <div className="neon-bar" key={row.name}>
      <span>{row.name}</span><span>{row.note}</span>
      <i><b style={{ width: `${row.percent}%` }} /></i>
    </div>
  ));
}

export default function Dashboard({ activeRoadmapEntry, onResetStudent, onRoadmapGenerated }) {
  const profile = loadOnboardingProfile();
  const track = profile?.career_track;
  const phases = activeRoadmapEntry?.roadmap?.phases || [];
  const { completedPhaseIds } = useRoadmapProgress(activeRoadmapEntry?.id);
  const done = phases.map((p, i) => completedPhaseIds.includes(getPhaseProgressId(p, i)));
  const count = done.filter(Boolean).length;
  const current = done.indexOf(false);
  const percent = phases.length ? Math.round((count / phases.length) * 100) : 0;
  const [market, setMarket] = useState(null);

  useEffect(() => {
    getLatestMarketDataset().then(setMarket).catch(() => setMarket(null));
  }, []);

  const demand = [...(market?.skills_by_track?.[track] || [])]
    .sort((a, b) => b.demand_percent - a.demand_percent)
    .slice(0, 6)
    .map((s) => ({ name: s.name, percent: s.demand_percent, note: `${s.total_jobs} of ${s.denominator_jobs} jobs` }));
  const skills = (profile?.skills || []).slice(0, 6).map((s) => ({
    name: s.skill_name,
    percent: Math.round((s.correct_answers / s.question_count) * 100),
    note: `${s.correct_answers}/${s.question_count} correct`,
  }));

  return (
    <div className="neon">
      <header className="neon-hero">
        <h1>Your career roadmap</h1>
        <p>{profile?.career_goal_title}. Built from your skills check and sampled Pakistan job postings.</p>
      </header>

      {profile && phases.length > 0 && <RoadmapUpdate profile={profile} onUpdated={onRoadmapGenerated} />}

      <section className="neon-card">
        <div className="neon-row">
          <strong>{count} of {phases.length} phases complete ({percent}%)</strong>
          <Link to="/progress">Update progress</Link>
        </div>
        {phases.length ? (
          <ol className="neon-path">
            {phases.map((phase, i) => (
              <li key={getPhaseProgressId(phase, i)} className={done[i] ? "done" : i === current ? "current" : ""}>
                <span className="neon-node">{done[i] ? "✓" : i + 1}</span>
                <h3>{phase.title}</h3>
                {i === current && <em>You are here</em>}
              </li>
            ))}
          </ol>
        ) : (
          <p>No roadmap yet. <Link to="/roadmap">Create your roadmap</Link></p>
        )}
      </section>

      <div className="neon-grid">
        <section className="neon-card">
          <h2>Your skills check</h2>
          {skills.length ? <Bars rows={skills} /> : <p>Reset and retake the skills check to see scores here.</p>}
        </section>
        <section className="neon-card">
          <h2>Market demand (Pakistan)</h2>
          {demand.length ? <Bars rows={demand} /> : <p>No market data loaded. Refresh it below.</p>}
        </section>
        <section className="neon-card">
          <h2>Next checkpoint</h2>
          <p>{phases[current]?.title || (phases.length ? "All phases complete" : "Create a roadmap first")}</p>
          <Link className="neon-button" to={phases.length ? "/progress" : "/roadmap"}>Start learning</Link>
        </section>
      </div>

      <div className="neon-row">
        <MarketRefreshButton />
        <button type="button" className="neon-link" onClick={onResetStudent}>Reset and retake skills check</button>
      </div>
    </div>
  );
}
