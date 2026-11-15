import React, { useEffect, useRef, useState } from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, Routes, Route, useLocation } from "react-router-dom";
import MainHeader from "./components/MainHeader";
import SidebarNav from "./components/SidebarNav";
import AmbientBackground from "./components/AmbientBackground";
import Dashboard from "./features/dashboard/Dashboard";
import RoadmapGenerator from "./features/roadmap-generator/RoadmapGenerator";
import MarketIntelligence from "./features/market-intelligence/MarketIntelligence";
import SkillAssessment from "./features/skill-assessment/SkillAssessment";
import LearningResources from "./features/learning-resources/LearningResources";
import ProgressTracking from "./features/progress-tracking/ProgressTracking";
import RoadmapHistory from "./features/roadmap-history/RoadmapHistory";
import Settings from "./features/settings/Settings";
import { loadRoadmapHistory, saveRoadmapHistory } from "./services/roadmapHistory";
import { loadTheme, saveTheme } from "./services/themes";
import "./styles/global.css";
import "./styles/theme.css";

function AppShell() {
  const location = useLocation();
  const mainRef = useRef(null);
  const [documentVisible, setDocumentVisible] = useState(
    () => document.visibilityState === "visible",
  );
  const [roadmapHistory, setRoadmapHistory] = useState(loadRoadmapHistory);
  const [theme, setTheme] = useState(loadTheme);

  useEffect(() => {
    const updateVisibility = () => {
      setDocumentVisible(document.visibilityState === "visible");
    };

    document.addEventListener("visibilitychange", updateVisibility);
    return () => document.removeEventListener("visibilitychange", updateVisibility);
  }, []);

  useEffect(() => {
    if (mainRef.current) {
      mainRef.current.scrollTop = 0;
    }
  }, [location.pathname]);

  const handleRoadmapGenerated = (roadmap) => {
    const updatedHistory = saveRoadmapHistory(roadmap);
    setRoadmapHistory(updatedHistory);
    return updatedHistory[0]?.id || null;
  };
  const handleThemeChange = (nextTheme) => {
    setTheme(nextTheme);
    saveTheme(nextTheme);
  };

  return (
    <div className="app-shell">
      <div className="desktop-window-frame">
        <AmbientBackground />
        <MainHeader />
        <div className="app-body">
          <aside className="app-sidebar" aria-label="Primary navigation">
            <SidebarNav hasRoadmapHistory={roadmapHistory.length > 0} />
          </aside>
          <main className="app-main" ref={mainRef}>
            <div
              key={location.pathname}
              className={
                documentVisible
                  ? "route-transition route-transition-animated"
                  : "route-transition"
              }
            >
              <Routes location={location}>
                <Route
                  path="/"
                  element={<Dashboard activeRoadmapEntry={roadmapHistory[0] || null} />}
                />
                <Route
                  path="/roadmap"
                  element={<RoadmapGenerator onRoadmapGenerated={handleRoadmapGenerated} />}
                />
                <Route path="/market" element={<MarketIntelligence />} />
                <Route path="/assessment" element={<SkillAssessment />} />
                <Route path="/resources" element={<LearningResources />} />
                <Route
                  path="/progress"
                  element={<ProgressTracking history={roadmapHistory} />}
                />
                <Route
                  path="/history"
                  element={<RoadmapHistory history={roadmapHistory} />}
                />
                <Route
                  path="/settings"
                  element={<Settings theme={theme} onThemeChange={handleThemeChange} />}
                />
              </Routes>
            </div>
          </main>
        </div>
      </div>
    </div>
  );
}

function App() {
  return (
    <BrowserRouter>
      <AppShell />
    </BrowserRouter>
  );
}

const root = ReactDOM.createRoot(document.getElementById("root"));
root.render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);