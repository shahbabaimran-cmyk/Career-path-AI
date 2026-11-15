import { useState } from "react";
import { Link } from "react-router-dom";
import { Icon } from "../../components/Icons";
import { formatRelativeDate } from "../../types/roadmap";
import RoadmapResult from "../roadmap-generator/RoadmapResult";
import "../../styles/roadmapHistory.css";

export default function RoadmapHistory({ history = [] }) {
  const [selectedEntry, setSelectedEntry] = useState(null);

  if (selectedEntry) {
    return (
      <RoadmapResult
        roadmap={selectedEntry.roadmap}
        progressId={selectedEntry.id}
        onReset={() => setSelectedEntry(null)}
        onResetLabel="Back to Roadmap History"
      />
    );
  }

  return (
    <section className="roadmap-history-page">
      <header className="roadmap-history-header">
        <div>
          <h1>Roadmap History</h1>
          <p>Open a roadmap you generated earlier.</p>
        </div>
        <Link className="history-new-roadmap" to="/roadmap">
          <Icon name="map" size={15} />
          <span>New Roadmap</span>
        </Link>
      </header>

      {history.length === 0 ? (
        <div className="roadmap-history-empty">
          <span className="history-empty-icon">
            <Icon name="history" size={22} />
          </span>
          <h2>No saved roadmaps</h2>
          <p>Roadmaps you generate will appear here.</p>
          <Link to="/roadmap" className="history-empty-action">Create a roadmap</Link>
        </div>
      ) : (
        <div className="roadmap-history-list">
          <div className="history-list-heading">
            <h2>Generated Roadmaps</h2>
            <span>{history.length} saved</span>
          </div>
          {history.map((entry) => {
            const phaseCount = entry.roadmap.phases?.length || 0;
            const generatedAt = entry.generated_at || entry.roadmap.generated_at;

            return (
              <article className="roadmap-history-item" key={entry.id}>
                <span className="history-item-icon">
                  <Icon name="map" size={18} />
                </span>
                <div className="history-item-details">
                  <h3>{entry.career_goal_title || entry.roadmap.career_goal_title || "Career roadmap"}</h3>
                  <p>
                    {generatedAt && (
                      <>
                        Generated {formatRelativeDate(generatedAt)}
                        <span aria-hidden="true"> · </span>
                      </>
                    )}
                    {phaseCount} {phaseCount === 1 ? "phase" : "phases"}
                  </p>
                </div>
                <button
                  type="button"
                  className="history-view-button"
                  onClick={() => setSelectedEntry(entry)}
                >
                  View roadmap
                  <Icon name="arrowRight" size={14} />
                </button>
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}
