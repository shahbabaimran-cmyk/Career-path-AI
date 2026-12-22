import { useEffect, useState } from "react";
import {
  getLatestMarketDataset,
  getMarketProfile,
  refreshMarketDataset,
} from "../../services/agents";
import MarketVideos from "./MarketVideos";
import VideoAgent from "../../components/VideoAgent";

import { getMarketRequirementView } from "./marketRequirements";
import "../../styles/agents.css";

const TRACKS = [
  { value: "web_development", label: "Web Development" },
  { value: "ml_ai_engineering", label: "ML/AI Engineering" },
];

function formatDate(value) {
  if (!value) return "Not reported";
  return new Date(value).toLocaleString();
}

export default function MarketIntelligence() {
  const [track, setTrack] = useState(TRACKS[0].value);
  const [profile, setProfile] = useState(null);
  const [datasetSkills, setDatasetSkills] = useState(null);
  const [loading, setLoading] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setProfile(null);
    setDatasetSkills(null);
    setError("");
    setLoaded(false);
    getMarketProfile(track)
      .then((result) => {
        if (active) setProfile(result);
      })
      .catch((requestError) => {
        const message = typeof requestError?.message === "string"
          ? requestError.message
          : "";
        if (active && !message.startsWith("No market snapshot")) {
          setError(message || "Unable to load saved job requirements.");
        }
      })
      .finally(() => {
        if (active) setLoaded(true);
      });
    getLatestMarketDataset()
      .then((snapshot) => {
        if (active) {
          setDatasetSkills(snapshot.skills_by_track?.[track] || []);
        }
      })
      .catch((requestError) => {
        const message = typeof requestError?.message === "string"
          ? requestError.message
          : "";
        if (
          active
          && !message.startsWith("No job-market dataset has been collected yet")
        ) {
          setError(message || "Unable to load extracted market skills.");
        }
      });
    return () => { active = false; };
  }, [track]);

  const handleRefresh = async () => {
    setLoading(true);
    setError("");
    try {
      await refreshMarketDataset();
      const [result, snapshot] = await Promise.all([
        getMarketProfile(track),
        getLatestMarketDataset(),
      ]);
      setProfile(result);
      setDatasetSkills(snapshot.skills_by_track?.[track] || []);
      setLoaded(true);
    } catch (requestError) {
      setError(
        typeof requestError?.message === "string"
          ? requestError.message
          : "Unable to extract job requirements.",
      );
      setProfile(null);
      setLoaded(true);
    } finally {
      setLoading(false);
    }
  };

  const requirementView = getMarketRequirementView(profile, datasetSkills);

  return (
    <main className="agent-page">
      <header className="agent-header">
        <h1>Role requirements</h1>
      </header>

      <section className="agent-panel">
        <div className="agent-controls">
          <label>
            Career track
            <select
              className="agent-select"
              value={track}
              onChange={(event) => setTrack(event.target.value)}
            >
              {TRACKS.map((item) => (
                <option key={item.value} value={item.value}>{item.label}</option>
              ))}
            </select>
          </label>
          <button
            type="button"
            className="agent-button"
            disabled={loading}
            onClick={handleRefresh}
          >
            {loading ? "Collecting both tracks..." : "Refresh both market tracks"}
          </button>
        </div>
        <div className="agent-muted">
          Refresh collects Web Development and ML/AI Engineering; the selector filters
          the displayed track.
        </div>
        {error && <div className="agent-error" role="alert">{error}</div>}
      </section>

      {!profile && !loaded && (
        <div className="agent-muted" aria-live="polite">Loading saved requirements...</div>
      )}
      {!profile && loaded && !error && (
        <section className="agent-panel">
          <div className="agent-muted">
            No saved requirements for this career track yet. Refresh to collect job
            postings and extract the skills employers require.
          </div>
        </section>
      )}

      {profile && (
        <>
          <div className="market-update-meta">
            Sources: {profile.source_name} · Updated {formatDate(profile.last_successful_collection_at)}
          </div>

          <section className="agent-panel market-requirements">
            <h2>Required skills across job postings</h2>
            {requirementView.requiredSkills.length === 0 ? (
              <div className="agent-muted">No required skills found in the saved postings.</div>
            ) : (
              <ul className="market-skill-list">
                {requirementView.requiredSkills.map((skill) => (
                  <li key={skill.skill_id}>{skill.name}</li>
                ))}
              </ul>
            )}
          </section>

          {(requirementView.preferredSkills.length > 0
            || requirementView.alternativeSkills.length > 0) && (
            <section className="agent-panel market-requirements">
              <h2>Preferred skills and alternatives</h2>
              {requirementView.preferredSkills.length > 0 && (
                <>
                  <h3>Preferred</h3>
                  <ul className="market-skill-list">
                    {requirementView.preferredSkills.map((skill) => (
                      <li key={skill.skill_id}>{skill.name}</li>
                    ))}
                  </ul>
                </>
              )}
              {requirementView.alternativeSkills.length > 0 && (
                <>
                  <h3>Alternative technologies</h3>
                  <ul className="market-skill-list">
                    {requirementView.alternativeSkills.map((skill) => (
                      <li key={skill.skill_id}>{skill.name}</li>
                    ))}
                  </ul>
                </>
              )}
            </section>
          )}

          <section className="agent-panel market-requirements">
            <h2>Skills by posting</h2>
            {requirementView.postings.length === 0 ? (
              <div className="agent-muted">No postings with recognized required skills.</div>
            ) : (
              <div className="market-posting-list">
                {requirementView.postings.map((job) => (
                  <article className="market-posting-card" key={job.source_url}>
                    <h3>
                      <a href={job.source_url} target="_blank" rel="noreferrer">
                        {job.title}
                      </a>
                    </h3>
                    <div className="market-posting-meta">
                      {[job.company, job.location, job.source_provider]
                        .filter(Boolean)
                        .join(" · ")}
                    </div>
                    {job.required_skills.length > 0 && (
                      <>
                        <strong>Required</strong>
                        <ul className="market-skill-list" aria-label="Required skills">
                          {job.required_skills.map((skill) => <li key={skill}>{skill}</li>)}
                        </ul>
                      </>
                    )}
                    {job.preferred_skills.length > 0 && (
                      <>
                        <strong>Preferred</strong>
                        <ul className="market-skill-list" aria-label="Preferred skills">
                          {job.preferred_skills.map((skill) => <li key={skill}>{skill}</li>)}
                        </ul>
                      </>
                    )}
                    {job.alternative_skills.length > 0 && (
                      <>
                        <strong>Alternative technologies</strong>
                        <ul className="market-skill-list" aria-label="Alternative technologies">
                          {job.alternative_skills.map((skill) => <li key={skill}>{skill}</li>)}
                        </ul>
                      </>
                    )}
                  </article>
                ))}
              </div>
            )}
          </section>

          <section className="agent-panel market-transcripts">
            <h2>Transcript topics for the roadmap</h2>
            {requirementView.transcriptTopics.length === 0 ? (
              <div className="agent-muted">
                No accessible captions produced transcript topics for the required
                skills in this refresh.
              </div>
            ) : (
              <div className="market-topic-list">
                {requirementView.transcriptTopics.map((entry) => (
                  <article className="market-topic-card" key={entry.skillId}>
                    <h3>{entry.skillName}</h3>
                    <ul className="market-skill-list">
                      {entry.topics.map((topic) => <li key={topic}>{topic}</li>)}
                    </ul>
                  </article>
                ))}
              </div>
            )}
          </section>

          <VideoAgent track={track} />
          
          <MarketVideos track={track} onProfileUpdated={setProfile} />
        </>
      )}
    </main>
  );
}
