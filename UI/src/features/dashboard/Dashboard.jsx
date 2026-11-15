import { motion, useReducedMotion } from "framer-motion";
import { Link } from "react-router-dom";
import { Icon } from "../../components/Icons";
import useRoadmapProgress from "../../hooks/useRoadmapProgress";
import { getPhaseProgressId } from "../../services/roadmapProgress";
import "../../styles/dashboard.css";

const MotionLink = motion.create(Link);

const reveal = {
  hidden: { opacity: 0, y: 14 },
  visible: { opacity: 1, y: 0, transition: { duration: 0.48, ease: [0.22, 0.61, 0.36, 1] } },
};

const stagger = {
  hidden: { opacity: 1 },
  visible: { opacity: 1, transition: { staggerChildren: 0.075, delayChildren: 0.04 } },
};

const rowReveal = {
  hidden: { opacity: 0, y: 9 },
  visible: { opacity: 1, y: 0, transition: { duration: 0.36, ease: "easeOut" } },
};

const tools = [
  {
    id: "market",
    icon: "trendingUp",
    title: "Market Intelligence",
    description: "Compare role demand, skills, and salary ranges.",
    link: "/market",
    status: "In development",
  },
  {
    id: "assessment",
    icon: "checkCircle",
    title: "Skill Assessment",
    description: "Identify the skills to strengthen for your target role.",
    link: "/assessment",
    status: "In development",
  },
  {
    id: "resources",
    icon: "bookOpen",
    title: "Learning Resources",
    description: "Find learning material and practice for your roadmap.",
    link: "/resources",
    status: "Planned",
  },
  {
    id: "progress",
    icon: "chart",
    title: "Progress Tracking",
    description: "See how far you are from becoming job ready.",
    link: "/progress",
    status: "Available now",
  },
];

function getJourneyPoint(progress) {
  const t = Math.min(1, Math.max(0, progress));
  const inverse = 1 - t;
  return {
    x:
      inverse ** 3 * 8 +
      3 * inverse ** 2 * t * 18 +
      3 * inverse * t ** 2 * 82 +
      t ** 3 * 92,
    y:
      inverse ** 3 * 70 +
      3 * inverse ** 2 * t * 6 +
      3 * inverse * t ** 2 * 6 +
      t ** 3 * 70,
  };
}

export default function Dashboard({ activeRoadmapEntry }) {
  const reduceMotion = useReducedMotion();
  const initial = reduceMotion ? false : "hidden";
  const phases = Array.isArray(activeRoadmapEntry?.roadmap?.phases)
    ? activeRoadmapEntry.roadmap.phases
    : [];
  const { completedPhaseIds, progressError } = useRoadmapProgress(activeRoadmapEntry?.id);
  const completed = new Set(completedPhaseIds);
  const completedCount = phases.filter((phase, index) =>
    completed.has(getPhaseProgressId(phase, index)),
  ).length;
  const journeyProgress = phases.length ? completedCount / phases.length : 0;
  const journeyPercent = Math.round(journeyProgress * 100);
  const jobReady = phases.length > 0 && completedCount === phases.length;
  const currentPhaseIndex = phases.findIndex(
    (phase, index) => !completed.has(getPhaseProgressId(phase, index)),
  );
  const currentPhase = phases[currentPhaseIndex];
  const currentStage = jobReady
    ? "Job ready"
    : currentPhase?.title || (phases.length ? "Keep going" : "Choose a role");
  const journeyPoint = getJourneyPoint(journeyProgress);
  const milestoneIndexes = phases.length
    ? [
        ...new Set([
          0,
          currentPhaseIndex === -1 ? phases.length - 1 : currentPhaseIndex,
          phases.length - 1,
        ]),
      ].sort((left, right) => left - right)
    : [];
  const orbitMilestones = phases.length
    ? milestoneIndexes.map((phaseIndex, index) => {
        const phase = phases[phaseIndex];
        const isComplete = completed.has(getPhaseProgressId(phase, phaseIndex));
        const isCurrent = phaseIndex === currentPhaseIndex;

        return {
          key: getPhaseProgressId(phase, phaseIndex),
          title: phase.title || `Phase ${phaseIndex + 1}`,
          step: String(phaseIndex + 1).padStart(2, "0"),
          status: isComplete ? "complete" : isCurrent ? "current" : "upcoming",
          statusLabel: isComplete ? "COMPLETE" : isCurrent ? "IN PROGRESS" : "UP NEXT",
          position: index + 1,
        };
      })
    : [
        { key: "direction", title: "Choose a role", step: "01", status: "current", statusLabel: "IN PROGRESS", position: 1 },
        { key: "skills", title: "Build your skills", step: "02", status: "upcoming", statusLabel: "UP NEXT", position: 2 },
        { key: "ready", title: "Become job ready", step: "03", status: "upcoming", statusLabel: "UP NEXT", position: 3 },
      ];
  const goalTitle =
    activeRoadmapEntry?.career_goal_title ||
    activeRoadmapEntry?.roadmap?.career_goal_title ||
    "your target role";

  return (
    <div className="dashboard-container">
      <header className="dashboard-page-header">
        <div>
          <p className="dashboard-kicker">CAREER WORKSPACE</p>
          <h1 className="dashboard-page-title">Make your next move count.</h1>
          <p className="dashboard-page-description">
            Turn a career goal into a practical plan, built around your experience and time.
          </p>
        </div>
      </header>

      <motion.section
        className="dashboard-feature"
        aria-labelledby="roadmap-feature-title"
        variants={reveal}
        initial={initial}
        whileInView="visible"
        viewport={{ once: true, amount: 0.18 }}
      >
        <div className="dashboard-feature-copy">
          <p className="dashboard-feature-label">AVAILABLE NOW</p>
          <h2 id="roadmap-feature-title">Dynamic Roadmap Generator</h2>
          <p>
            Get a step-by-step learning plan for the role you want, shaped by what you
            already know and how much time you can study.
          </p>
          <Link
            to={activeRoadmapEntry ? "/progress" : "/roadmap"}
            className="dashboard-primary-action"
          >
            {activeRoadmapEntry ? "Continue your journey" : "Build your roadmap"}
            <Icon name="arrowRight" size={16} />
          </Link>
          <div className="dashboard-journey-summary" aria-live="polite">
            <div className="dashboard-journey-status">
              <span className="journey-here-label">
                <i aria-hidden="true" />
                YOU ARE HERE
              </span>
              <strong>{currentStage}</strong>
            </div>
            <div
              className="dashboard-journey-meter"
              role="progressbar"
              aria-label={`Progress toward job ready for ${goalTitle}`}
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={journeyPercent}
            >
              <span style={{ width: `${journeyPercent}%` }} />
            </div>
            <div className="dashboard-journey-footer">
              <span>
                {phases.length
                  ? `${completedCount} of ${phases.length} phases complete`
                  : "Your first step starts with a roadmap"}
              </span>
              <span className={jobReady ? "journey-goal reached" : "journey-goal"}>
                JOB READY
              </span>
            </div>
            {progressError && <p className="journey-progress-error" role="alert">{progressError}</p>}
          </div>
        </div>

        <div className="career-orbit-visual" aria-hidden="true">
          <div className="career-orbit-heading">
            <span>YOUR CAREER ORBIT</span>
            <strong>{journeyPercent}<small>%</small></strong>
          </div>
          <span className="career-orbit-grid" />
          <span className="career-orbit-ring" />
          <div className="career-orbit-globe">
            <svg className="career-planet-map" viewBox="0 0 320 320">
              <g className="career-planet-longitudes">
                <ellipse cx="160" cy="160" rx="54" ry="148" />
                <ellipse cx="160" cy="160" rx="112" ry="148" />
                <ellipse cx="160" cy="160" rx="148" ry="52" />
                <ellipse cx="160" cy="160" rx="148" ry="104" />
              </g>
              <g className="career-planet-land">
                <path d="m55 77 19-16 25 4 11 14 22 5 7 19-15 12-7 20-20 8-12-13-19-4-10-19-16-4-5-14z" />
                <path d="m112 151 20 8 13 19-5 25-12 21-8 26-15 9-7-21-10-18 4-24-9-18 10-17z" />
                <path d="m171 67 22-13 22 7 13-7 18 12 27 4 10 18-13 14-27-5-17 13-17-7-16 13-14-10-21 4-13-18 8-18z" />
                <path d="m203 145 22-7 21 12 8 19 17 9-3 20-19 8-7 22-15 15-16-12 2-23-14-13 5-18-15-13z" />
                <path d="m72 239 22-8 18 10-5 14-22 8-18-8z" />
                <path d="m251 248 18-7 11 12-12 13-18-5z" />
              </g>
              <path className="career-planet-route-detail" d="M33 193c34-32 58-26 82-2s47 34 71 8 46-33 101-3" />
            </svg>
            <span className="career-planet-highlight" />
          </div>
          <svg className="career-planet-progress-ring" viewBox="0 0 100 100">
            <circle className="career-planet-progress-track" cx="50" cy="50" r="47" pathLength="100" />
            <motion.circle
              className="career-planet-progress-value"
              cx="50"
              cy="50"
              r="47"
              pathLength="100"
              initial={false}
              animate={{ strokeDashoffset: 100 - journeyPercent }}
              transition={reduceMotion ? { duration: 0 } : { duration: 1, ease: "easeInOut" }}
            />
          </svg>
          <svg className="career-journey-route" viewBox="0 0 100 100" preserveAspectRatio="none">
            <path className="career-journey-track" pathLength="1" d="M 8 70 C 18 6, 82 6, 92 70" />
            <motion.path
              className="career-journey-track-progress"
              pathLength="1"
              d="M 8 70 C 18 6, 82 6, 92 70"
              initial={false}
              animate={{ strokeDashoffset: 1 - journeyProgress }}
              transition={reduceMotion ? { duration: 0 } : { duration: 0.9, ease: "easeInOut" }}
            />
            <circle className="career-journey-start" cx="8" cy="70" r="1.5" />
            <motion.g
              className="career-journey-marker"
              initial={reduceMotion ? false : { x: 8, y: 70 }}
              animate={{ x: journeyPoint.x, y: journeyPoint.y }}
              transition={reduceMotion ? { duration: 0 } : { type: "spring", stiffness: 58, damping: 17 }}
            >
              <circle className="career-journey-marker-halo" r="5" />
              <circle className="career-journey-marker-core" r="2" />
            </motion.g>
            <circle className="career-journey-end" cx="92" cy="70" r="2" />
          </svg>
          {orbitMilestones.map((milestone) => (
            <div
              className={`career-orbit-milestone milestone-${milestone.position} is-${milestone.status}`}
              key={milestone.key}
            >
              <span className="career-orbit-milestone-step">{milestone.step}</span>
              <span className="career-orbit-milestone-copy">
                <small>{milestone.statusLabel}</small>
                <strong>{milestone.title}</strong>
              </span>
            </div>
          ))}
          <div className="career-orbit-caption">
            <span>{goalTitle}</span>
            <strong>{phases.length ? `${completedCount} / ${phases.length} phases` : "A path built around you"}</strong>
          </div>
        </div>

        <ol className="dashboard-process" aria-label="Roadmap setup">
          <li>
            <span>01</span>
            <div><strong>Choose a role</strong><small>Set a clear direction</small></div>
          </li>
          <li>
            <span>02</span>
            <div><strong>Add your experience</strong><small>Start from what you know</small></div>
          </li>
          <li>
            <span>03</span>
            <div><strong>Set your pace</strong><small>Make the plan fit your week</small></div>
          </li>
        </ol>
      </motion.section>

      <motion.section
        className="dashboard-section"
        aria-labelledby="tools-heading"
        variants={reveal}
        initial={initial}
        whileInView="visible"
        viewport={{ once: true, amount: 0.12 }}
      >
        <div className="dashboard-section-heading">
          <div>
            <p className="dashboard-section-kicker">IN THE WORKSPACE</p>
            <h2 id="tools-heading">More career tools</h2>
          </div>
          <span>Additional tools in development</span>
        </div>

        <motion.div
          className="dashboard-tool-list"
          variants={stagger}
          initial={initial}
          whileInView="visible"
          viewport={{ once: true, amount: 0.12 }}
        >
          {tools.map((tool) => (
            <MotionLink
              to={tool.link}
              className="dashboard-tool-row"
              key={tool.id}
              variants={rowReveal}
            >
              <span className="dashboard-tool-icon" aria-hidden="true">
                <Icon name={tool.icon} size={17} />
              </span>
              <span className="dashboard-tool-copy">
                <strong>{tool.title}</strong>
                <span>{tool.description}</span>
              </span>
              <span className="dashboard-tool-status">{tool.status}</span>
              <Icon name="arrowRight" size={15} className="dashboard-tool-arrow" />
            </MotionLink>
          ))}
        </motion.div>
      </motion.section>
    </div>
  );
}
