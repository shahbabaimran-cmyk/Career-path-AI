import React, { useEffect, useRef, useState } from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, Routes, Route, Navigate, useLocation, useNavigate } from "react-router-dom";
import MainHeader from "./components/MainHeader";
import SidebarNav from "./components/SidebarNav";
import AmbientBackground from "./components/AmbientBackground";
import Dashboard from "./features/dashboard/Dashboard";
import RoadmapGenerator from "./features/roadmap-generator/RoadmapGenerator";
import MarketIntelligence from "./features/market-intelligence/MarketIntelligence";
import Onboarding from "./features/onboarding/Onboarding";
import ProgressTracking from "./features/progress-tracking/ProgressTracking";
import RoadmapHistory from "./features/roadmap-history/RoadmapHistory";
import LearningResources from "./features/learning-resources/LearningResources";
import SkillAssessment from "./features/skill-assessment/SkillAssessment";
import Settings from "./features/settings/Settings";
import { loadRoadmapHistory, saveRoadmapHistory } from "./services/roadmapHistory";
import { loadTheme, saveTheme } from "./services/themes";
import { loadOnboardingProfile } from "./services/onboarding";
import { clearSavedStudentData } from "./services/studentData";
import "./styles/global.css";
import "./styles/theme.css";
import "./styles/neon.css";

function AppShell() {
  const location = useLocation();
  const navigate = useNavigate();
  const mainRef = useRef(null);
  const [documentVisible, setDocumentVisible] = useState(
    () => document.visibilityState === "visible",
  );
  const [roadmapHistory, setRoadmapHistory] = useState(loadRoadmapHistory);
  const [theme, setTheme] = useState(loadTheme);
  const [onboardingProfile, setOnboardingProfile] = useState(loadOnboardingProfile);
  const hasCompletedOnboarding = Boolean(onboardingProfile);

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
  const handleOnboardingComplete = (profile) => {
    setOnboardingProfile(profile);
    navigate("/roadmap", { replace: true });
  };
  const handleStudentReset = () => {
    if (!window.confirm(
      "Reset your saved roadmap, progress, and skills check? You will choose a career path and take the skills check again.",
    )) {
      return;
    }

    try {
      clearSavedStudentData();
    } catch (error) {
      window.alert(`Could not reset saved student data: ${error.message}`);
      return;
    }

    setOnboardingProfile(null);
    setRoadmapHistory([]);
    navigate("/onboarding", { replace: true });
  };

  return (
    <div className="app-shell">
      <div className="desktop-window-frame">
        <AmbientBackground />
        <MainHeader onboardingRequired={!hasCompletedOnboarding} />
        <div className={`app-body ${hasCompletedOnboarding ? "" : "onboarding-body"}`}>
          {hasCompletedOnboarding && (
            <aside className="app-sidebar" aria-label="Primary navigation">
              <SidebarNav hasRoadmapHistory={roadmapHistory.length > 0} />
            </aside>
          )}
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
                  path="/onboarding"
                  element={
                    hasCompletedOnboarding
                      ? <Navigate to="/roadmap" replace />
                      : <Onboarding onComplete={handleOnboardingComplete} />
                  }
                />
                <Route
                  path="/"
                  element={
                    hasCompletedOnboarding
                      ? (
                        <Dashboard
                          activeRoadmapEntry={roadmapHistory[0] || null}
                          onResetStudent={handleStudentReset}
                          onRoadmapGenerated={handleRoadmapGenerated}
                        />
                      )
                      : <Navigate to="/onboarding" replace />
                  }
                />
                <Route
                  path="/roadmap"
                  element={
                    hasCompletedOnboarding
                      ? <RoadmapGenerator
                          onboardingProfile={onboardingProfile}
                          onRoadmapGenerated={handleRoadmapGenerated}
                        />
                      : <Navigate to="/onboarding" replace />
                  }
                />
                <Route path="/market" element={hasCompletedOnboarding ? <MarketIntelligence /> : <Navigate to="/onboarding" replace />} />
                <Route path="/assessment" element={hasCompletedOnboarding ? <SkillAssessment /> : <Navigate to="/onboarding" replace />} />
                <Route path="/resources" element={hasCompletedOnboarding ? <LearningResources onboardingProfile={onboardingProfile} /> : <Navigate to="/onboarding" replace />} />
                <Route
                  path="/progress"
                  element={hasCompletedOnboarding ? <ProgressTracking history={roadmapHistory} /> : <Navigate to="/onboarding" replace />}
                />
                <Route
                  path="/history"
                  element={hasCompletedOnboarding ? <RoadmapHistory history={roadmapHistory} /> : <Navigate to="/onboarding" replace />}
                />
                <Route
                  path="/settings"
                  element={hasCompletedOnboarding ? <Settings theme={theme} onThemeChange={handleThemeChange} /> : <Navigate to="/onboarding" replace />}
                />
                <Route path="*" element={<Navigate to={hasCompletedOnboarding ? "/" : "/onboarding"} replace />} />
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