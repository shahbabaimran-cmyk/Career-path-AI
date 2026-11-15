import { useEffect, useState } from "react";
import { useLocation, NavLink } from "react-router-dom";
import { Icon } from "./Icons";

const GROUPS = [
  {
    title: "Core Suite",
    items: [
      { to: "/", label: "Overview", icon: "compass", active: true },
      { to: "/roadmap", label: "Dynamic Roadmap Generator", icon: "map" },
    ],
  },
  {
    title: "Career Intelligence",
    items: [
      { to: "/market", label: "Market Intelligence", icon: "trendingUp" },
      { to: "/assessment", label: "Skill Assessment", icon: "checkCircle" },
      { to: "/resources", label: "Learning Resources", icon: "bookOpen" },
      { to: "/progress", label: "Progress Tracking", icon: "chart" },
    ],
  },
  {
    title: "Workspace",
    items: [
      { to: "/settings", label: "Settings", icon: "settings" },
    ],
  },
];

export function SidebarNav({ hasRoadmapHistory = false }) {
  const location = useLocation();
  const [historyExpanded, setHistoryExpanded] = useState(location.pathname === "/history");

  useEffect(() => {
    if (hasRoadmapHistory || location.pathname === "/history") {
      setHistoryExpanded(true);
    }
  }, [hasRoadmapHistory, location.pathname]);

  return (
    <nav className="sidebar-nav" aria-label="Primary navigation">
      <div className="sidebar-inner">
        {/* Groups */}
        <div className="sidebar-scrollable">
          <div className="sidebar-group">
            <span className="sidebar-group-title">Core Suite</span>
            <div className="sidebar-linkgroup">
              {GROUPS[0].items.map((item) =>
                item.to === "/roadmap" ? (
                  <div className="sidebar-nav-parent" key={item.to}>
                    <NavLink
                      to={item.to}
                      className={({ isActive }) =>
                        isActive ? "sidebar-nav-item active" : "sidebar-nav-item"
                      }
                    >
                      <span className="nav-icon">
                        <Icon name={item.icon} size={17} />
                      </span>
                      <span className="nav-label">{item.label}</span>
                    </NavLink>
                    {hasRoadmapHistory && (
                      <button
                        type="button"
                        className="roadmap-history-toggle"
                        aria-label={historyExpanded ? "Hide roadmap history" : "Show roadmap history"}
                        aria-expanded={historyExpanded}
                        onClick={() => setHistoryExpanded((expanded) => !expanded)}
                      >
                        <span aria-hidden="true">{historyExpanded ? "⌄" : "›"}</span>
                      </button>
                    )}
                    {hasRoadmapHistory && historyExpanded && (
                      <NavLink
                        to="/history"
                        className={({ isActive }) =>
                          isActive
                            ? "sidebar-nav-item sidebar-nav-subitem active"
                            : "sidebar-nav-item sidebar-nav-subitem"
                        }
                      >
                        <span className="nav-icon">
                          <Icon name="history" size={16} />
                        </span>
                        <span className="nav-label">Roadmap History</span>
                      </NavLink>
                    )}
                  </div>
                ) : (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    end={item.active && item.to === "/"}
                    className={({ isActive }) =>
                      isActive ? "sidebar-nav-item active" : "sidebar-nav-item"
                    }
                  >
                    <span className="nav-icon">
                      <Icon name={item.icon} size={17} />
                    </span>
                    <span className="nav-label">{item.label}</span>
                  </NavLink>
                ),
              )}
            </div>
          </div>

          <div className="sidebar-group">
            <span className="sidebar-group-title">Career Intelligence</span>
            <div className="sidebar-linkgroup">
              {GROUPS[1].items.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  className={({ isActive }) =>
                    isActive ? "sidebar-nav-item active" : "sidebar-nav-item soon"
                  }
                >
                  <span className="nav-icon">
                    <Icon name={item.icon} size={17} />
                  </span>
                  <span className="nav-label">{item.label}</span>
                </NavLink>
              ))}
            </div>
          </div>

          <div className="sidebar-group">
            <span className="sidebar-group-title">Workspace</span>
            <div className="sidebar-linkgroup">
              {GROUPS[2].items.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  className={({ isActive }) =>
                    isActive ? "sidebar-nav-item active" : "sidebar-nav-item"
                  }
                >
                  <span className="nav-icon">
                    <Icon name={item.icon} size={17} />
                  </span>
                  <span className="nav-label">{item.label}</span>
                </NavLink>
              ))}
            </div>
          </div>
        </div>

      </div>
    </nav>
  );
}

export default SidebarNav;
