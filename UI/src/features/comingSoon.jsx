import { Link } from "react-router-dom";
import { Icon } from "../components/Icons";
import "../styles/dashboard.css";
import "../styles/comingSoon.css";

export function ComingSoon({ title, description, badgeLabel, subtitle, heading, ctaHeading, ctaDesc, to, ctaText }) {
  return (
    <div className="coming-soon-module-page">
      <header className="module-page-header">
        <h1 className="preview-title">{title}</h1>
        <p className="preview-lead">{description}</p>
        <span className="module-status">{badgeLabel}</span>
      </header>

      <section className="module-next-step">
        <div>
          <h2 className="preview-section-title">{heading}</h2>
          <p className="preview-subtext">{subtitle}</p>
          <h3 className="cta-heading">{ctaHeading}</h3>
          <p className="cta-desc">{ctaDesc}</p>
        </div>
        <Link to={to} className="btn-preview-cta">
          <span>{ctaText}</span>
          <Icon name="arrowRight" size={14} />
        </Link>
      </section>
    </div>
  );
}

export function MarketIntelligence() {
  return (
    <ComingSoon
      title="Market Intelligence"
      description="Compare in-demand skills, salary ranges, and market trends for your target role."
      badgeLabel="In development"
      subtitle="Market data and salary insights are not available yet."
      heading="Plan your next step"
      ctaHeading="Create a roadmap"
      ctaDesc="Set a target role and study schedule."
      to="/roadmap"
      ctaText="Create roadmap"
    />
  );
}

export function SkillAssessment() {
  return (
    <ComingSoon
      title="Skill Assessment"
      description="Compare your current skills with the requirements of a target role."
      badgeLabel="In development"
      subtitle="Assessment is not available yet. You can include your current skills when creating a roadmap."
      heading="Plan your next step"
      ctaHeading="Create a personalized roadmap"
      ctaDesc="Include your experience and current skills."
      to="/roadmap"
      ctaText="Create roadmap"
    />
  );
}

export function LearningResources() {
  return (
    <ComingSoon
      title="Learning Resources"
      description="Find courses, documentation, and projects that support the topics in your roadmap."
      badgeLabel="Planned"
      subtitle="A resource library is planned. Generated roadmaps currently include suggested topics and projects."
      heading="Start with a roadmap"
      ctaHeading="Generate a roadmap"
      ctaDesc="Each plan includes topics and project suggestions."
      to="/roadmap"
      ctaText="Create roadmap"
    />
  );
}

export function ProgressTracking() {
  return (
    <ComingSoon
      title="Progress Tracking"
      description="Track completed roadmap phases and project milestones."
      badgeLabel="Planned"
      subtitle="Progress tracking is planned. Your saved roadmaps include phases and estimated durations."
      heading="Start with a roadmap"
      ctaHeading="Create a roadmap"
      ctaDesc="Start with a target role and study schedule."
      to="/roadmap"
      ctaText="Create roadmap"
    />
  );
}
