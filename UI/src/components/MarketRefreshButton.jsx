import { useState } from "react";
import { refreshAllMarketProfiles } from "../services/agents";
import "../styles/agents.css";

export default function MarketRefreshButton() {
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const handleRefresh = async () => {
    setLoading(true);
    setMessage("");
    setError("");
    try {
      const result = await refreshAllMarketProfiles();
      const summaries = result.profiles.map((profile) => {
        const trackName =
          profile.career_track === "web_development" ? "Web" : "ML/AI";
        return `${trackName}: ${profile.dataset_size} jobs, ${profile.youtube_videos.length} videos; search: ${profile.web_search_status}; YouTube: ${profile.youtube_status}`;
      });
      setMessage(
        `Updated Pakistan market data. ${summaries.join(" · ")}` +
          (Object.keys(result.errors).length
            ? ` Failed: ${Object.entries(result.errors).map(([track, detail]) => `${track}: ${detail}`).join(" · ")}`
            : ""),
      );
    } catch (requestError) {
      setError(requestError.message || "Unable to refresh Pakistan market data.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="market-refresh-action">
      <button
        className="agent-button"
        type="button"
        onClick={handleRefresh}
        disabled={loading}
      >
        {loading ? "Searching and verifying..." : "Refresh Pakistan market + YouTube data"}
      </button>
      {message && <p className="agent-notice" role="status">{message}</p>}
      {error && <p className="agent-error" role="alert">{error}</p>}
    </div>
  );
}
