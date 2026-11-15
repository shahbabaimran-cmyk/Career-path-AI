import { Icon } from "./Icons";

export default function PhaseProgressButton({ completed, phaseTitle, onClick }) {
  return (
    <button
      className={`phase-progress-button ${completed ? "completed" : ""}`}
      type="button"
      aria-pressed={completed}
      aria-label={`${phaseTitle}: ${completed ? "completed" : "mark complete"}`}
      onClick={onClick}
    >
      <Icon name={completed ? "checkCircle" : "target"} size={15} />
      <span>{completed ? "Completed" : "Mark complete"}</span>
    </button>
  );
}
