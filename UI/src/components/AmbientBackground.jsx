import "../styles/ambient.css";

export default function AmbientBackground() {
  return (
    <div className="ambient-background" aria-hidden="true">
      <div className="ambient-light ambient-light-warm" />
      <div className="ambient-light ambient-light-cool" />
      <svg className="ambient-network" viewBox="0 0 1200 800" preserveAspectRatio="none">
        <path d="M75 165 205 225 345 160 470 250" />
        <path d="M730 115 870 195 1020 140 1140 235" />
        <path d="M130 650 280 570 430 660" />
        <path d="M780 620 925 530 1080 615" />
        <circle cx="205" cy="225" r="2" />
        <circle cx="345" cy="160" r="2" />
        <circle cx="870" cy="195" r="2" />
        <circle cx="1020" cy="140" r="2" />
        <circle cx="280" cy="570" r="2" />
        <circle cx="925" cy="530" r="2" />
      </svg>
      <div className="ambient-particles">
        {Array.from({ length: 6 }, (_, index) => (
          <span key={index} className={`ambient-particle particle-${index + 1}`} />
        ))}
      </div>
    </div>
  );
}
