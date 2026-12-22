import { useState } from "react";
import { Link, NavLink } from "react-router-dom";
import { Icon } from "./Icons";

export function MainHeader({ onboardingRequired = false }) {
  const [alertsOpen, setAlertsOpen] = useState(false);

  return (
    <header className="app-header">
      <div className="header-inner">
        <div className="header-left">
          <Link to="/" className="brand-link">
            <span className="brand-logo-sm" aria-hidden="true">
              <Icon name="target" size={18} />
            </span>
            <span className="brand-copy">
              <span className="brand-name-sm">
                CareerPath<span className="brand-ai-mark">AI</span>
              </span>
              <span className="brand-caption">CAREER WORKSPACE</span>
            </span>
          </Link>
        </div>

        {!onboardingRequired && (
          <nav className="header-primary-nav" aria-label="Main">
            <NavLink to="/" end className={({ isActive }) => isActive ? "header-nav-link active" : "header-nav-link"}>
              Apps
            </NavLink>
            <NavLink to="/roadmap" className={({ isActive }) => isActive ? "header-nav-link active" : "header-nav-link"}>
              Your roadmap
            </NavLink>
            <NavLink to="/resources" className={({ isActive }) => isActive ? "header-nav-link active" : "header-nav-link"}>
              Explore
            </NavLink>
            <NavLink to="/market" className={({ isActive }) => isActive ? "header-nav-link active" : "header-nav-link"}>
              Market
            </NavLink>
          </nav>
        )}

        {!onboardingRequired && (
          <div className="header-right">
            <div className="header-alert-wrap">
              <button
                type="button"
                className="header-icon-btn"
                aria-label="Alerts"
                aria-expanded={alertsOpen}
                aria-controls="header-alert-panel"
                title="Alerts"
                onClick={() => setAlertsOpen((open) => !open)}
              >
                <Icon name="bell" size={18} />
              </button>
              {alertsOpen && (
                <div className="header-alert-panel" id="header-alert-panel" role="status">
                  <strong>You’re all caught up</strong>
                  <p>Updates about your career journey will appear here.</p>
                </div>
              )}
            </div>
            <Link
              to="/settings"
              className="header-profile-link"
              aria-label="Profile and workspace settings"
              title="Profile and workspace settings"
            >
              <span className="header-profile-avatar" aria-hidden="true">
                <Icon name="user" size={18} />
              </span>
            </Link>
          </div>
        )}
      </div>
    </header>
  );
}

export default MainHeader;
