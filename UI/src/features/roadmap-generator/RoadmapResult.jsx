import React, { useState } from "react";
import { formatRelativeDate } from "../../types/roadmap";
import { Icon } from "../../components/Icons";
import PhaseProgressButton from "../../components/PhaseProgressButton";
import useRoadmapProgress from "../../hooks/useRoadmapProgress";
import { getPhaseProgressId } from "../../services/roadmapProgress";
import "../../styles/dashboard.css";
import "../../styles/roadmapProgress.css";

export default function RoadmapResult({
  roadmap,
  prioritizationNote,
  onReset,
  onResetLabel = "Edit Parameters & Regenerate",
  historyError,
  progressId,
}) {
  const [showJson, setShowJson] = useState(false);
  const { completedPhaseIds, progressError, togglePhase } = useRoadmapProgress(
    progressId || roadmap?.roadmap_id,
  );

  if (!roadmap) return null;

  const {
    career_goal_title,
    phases = [],
    roadmap_id,
    version,
    generated_at,
    change_summary,
    market_snapshot_id,
  } = roadmap;
  const completed = new Set(completedPhaseIds);
  const skillNames = new Map(
    phases.flatMap((phase) => phase.skills || []).map((skill) => [
      skill.skill_id,
      skill.name,
    ]),
  );

  const totalDays = phases.reduce((sum, p) => sum + (p.estimated_duration_days || 0), 0);
  const totalSkills = phases.reduce((sum, p) => sum + (p.skills?.length || 0), 0);
  const totalProjects = phases.reduce((sum, p) => sum + (p.portfolio_tasks?.length || 0), 0);

  return (
    <div className="roadmap-result-layout">
      {/* Top Navigation / Action Bar */}
      <div className="result-action-bar">
        <button onClick={onReset} className="btn-back-link">
          <Icon name="arrowLeft" size={16} />
          <span>{onResetLabel}</span>
        </button>

        <div className="result-quick-tools">
          <button
            onClick={() => window.print()}
            className="btn-tool-subtle"
            title="Print or Save PDF"
          >
            <span>Export View</span>
          </button>
          <button
            onClick={() => setShowJson(!showJson)}
            className="btn-tool-subtle"
            title="Inspect API payload"
          >
            <span>{showJson ? "Hide JSON" : "Raw Graph"}</span>
          </button>
        </div>
      </div>

      {historyError && (
        <div className="studio-error-banner" role="alert">
          Roadmap generated, but it could not be saved to history: {historyError}
        </div>
      )}
      {progressError && <p className="roadmap-progress-error" role="alert">{progressError}</p>}

      <div className="result-hero-card glass-card">
        <div className="result-hero-top">
          <div className="result-headline-group">
            <div className="result-badges-row">
              <span className="badge-roadmap-status">Generated roadmap</span>
              <span className="badge-roadmap-version">Version {version || "1.0"}</span>
            </div>
            <h1 className="result-career-title">{career_goal_title}</h1>
            <p className="result-id-line">
              Roadmap ID: <code>{roadmap_id?.slice(0, 12)}...</code>
              {generated_at && (
                <span className="result-generated-time">
                  · Generated {formatRelativeDate(generated_at)}
                </span>
              )}
            </p>
          </div>
        </div>

        {change_summary && (
          <div className="result-change-banner">
            <span>{change_summary}</span>
          </div>
        )}

        {prioritizationNote && (
          <div className="result-change-banner">
            <span>{prioritizationNote}</span>
          </div>
        )}

        <div className="result-metrics-grid">
          <div className="metric-box">
            <span className="metric-label">Estimated Timeline</span>
            <div className="metric-val-wrap">
              <span className="metric-value">~{totalDays}</span>
              <span className="metric-unit">Days</span>
            </div>
          </div>

          <div className="metric-box">
            <span className="metric-label">Curriculum Phases</span>
            <div className="metric-val-wrap">
              <span className="metric-value">{phases.length}</span>
            </div>
          </div>

          <div className="metric-box">
            <span className="metric-label">Core Competencies</span>
            <div className="metric-val-wrap">
              <span className="metric-value">{totalSkills}</span>
            </div>
          </div>

          <div className="metric-box">
            <span className="metric-label">Portfolio Deliverables</span>
            <div className="metric-val-wrap">
              <span className="metric-value">{totalProjects}</span>
            </div>
          </div>
        </div>
      </div>

      <div className="phases-container">
        <div className="phases-section-title-bar">
          <h2 className="phases-heading">Roadmap phases</h2>
          <span className="phases-subhead">
            Work through the skills and projects in each phase.
          </span>
        </div>

        <div className="phases-timeline-list">
          {phases.map((phase, idx) => {
            const phaseId = getPhaseProgressId(phase, idx);
            const isComplete = completed.has(phaseId);

            return (
            <div key={phase.phase_id || idx} className={`phase-card-glow ${isComplete ? "phase-complete" : ""}`}>
              <div className="phase-card-header">
                <div className="phase-title-left">
                  <span className="phase-number-chip">Phase {phase.order || idx + 1}</span>
                  <h3 className="phase-card-title">{phase.title || `Phase ${idx + 1}`}</h3>
                </div>
                <div className="phase-header-actions">
                  <PhaseProgressButton
                    completed={isComplete}
                    phaseTitle={phase.title || `Phase ${idx + 1}`}
                    onClick={() => togglePhase(phaseId)}
                  />
                  <div className="phase-duration-chip">
                    <Icon name="clock" size={14} />
                    <span>~{phase.estimated_duration_days} Days</span>
                  </div>
                </div>
              </div>

              <div className="phase-content-block">
                <div className="block-header">
                  <span className="block-title">Target Skills & Concepts</span>
                  <span className="block-count">{phase.skills?.length || 0} Skills</span>
                </div>

                <div className="skills-grid">
                  {phase.skills?.map((skill, sidx) => (
                    <div key={skill.skill_id || sidx} className="skill-card-inner">
                      <div className="skill-title-row">
                        <strong className="skill-name">{skill.name}</strong>
                        {skill.skill_id && (
                          <span className="skill-id-tag">{skill.skill_id}</span>
                        )}
                      </div>

                      {skill.prerequisites?.length > 0 && (
                        <div className="skill-prereqs-tag">
                          <span className="prereq-title">Prerequisites:</span>
                          <span className="prereq-items">
                            {skill.prerequisites
                              .map((skillId) => skillNames.get(skillId) || skillId)
                              .join(", ")}
                          </span>
                        </div>
                      )}

                      {skill.topics?.length > 0 && (
                        <div className="skill-topics-wrap">
                          {skill.topics.map((topic, tidx) => (
                            <span key={tidx} className="topic-pill">
                              {topic}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </div>

              {/* Portfolio Tasks Area */}
              {phase.portfolio_tasks?.length > 0 && (
                <div className="phase-content-block tasks-block">
                  <div className="block-header">
                    <span className="block-title">Portfolio Projects & Artifacts</span>
                    <span className="block-count">
                      {phase.portfolio_tasks.length} Deliverable
                      {phase.portfolio_tasks.length > 1 ? "s" : ""}
                    </span>
                  </div>

                  <div className="tasks-grid">
                    {phase.portfolio_tasks.map((task, tidx) => (
                      <div key={tidx} className="task-card-inner">
                        <div className="task-icon-box">
                          <Icon name="briefcase" size={16} />
                        </div>
                        <div className="task-text-body">
                          <h4 className="task-name">{task.title}</h4>
                          <p className="task-desc">{task.description}</p>
                          {task.related_skill_ids?.length > 0 && (
                            <div className="task-skills-row">
                              <span className="task-skill-label">Demonstrates:</span>
                              {task.related_skill_ids.map((id) => (
                                <span key={id} className="task-skill-pill">
                                  {id}
                                </span>
                              ))}
                            </div>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
            );
          })}
        </div>
      </div>

      {/* Raw JSON Debugging Drawer */}
      {showJson && (
        <div className="raw-response-glass">
          <div className="raw-header">
            <h4>Raw Graph Payload</h4>
            <button onClick={() => setShowJson(false)} className="btn-tool-subtle">
              Close
            </button>
          </div>
          <pre>{JSON.stringify(roadmap, null, 2)}</pre>
        </div>
      )}
    </div>
  );
}
