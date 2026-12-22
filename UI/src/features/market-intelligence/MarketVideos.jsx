import { useCallback, useEffect, useState } from "react";
import {
  getLearningResources,
  getVideoTranscript,
  refreshMarketProfile,
  transcribeAuthorizedMedia,
} from "../../services/agents";

function formatTimestamp(seconds) {
  const totalSeconds = Math.max(0, Math.floor(seconds || 0));
  const minutes = Math.floor(totalSeconds / 60);
  const remainingSeconds = String(totalSeconds % 60).padStart(2, "0");
  return `${minutes}:${remainingSeconds}`;
}

function transcriptText(transcript) {
  if (transcript.segments?.length) {
    return transcript.segments
      .map((segment) => (
        `[${formatTimestamp(segment.start_seconds)}] ${segment.text}`
      ))
      .join("\n");
  }
  return transcript.transcript_text || "";
}

export default function MarketVideos({ track, onProfileUpdated }) {
  const [resources, setResources] = useState(null);
  const [transcripts, setTranscripts] = useState({});
  const [files, setFiles] = useState({});
  const [authorized, setAuthorized] = useState({});
  const [activeVideo, setActiveVideo] = useState("");
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");

  const loadVideos = useCallback(
    () => getLearningResources(track),
    [track],
  );

  useEffect(() => {
    let active = true;
    setResources(null);
    setTranscripts({});
    setFiles({});
    setAuthorized({});
    setError("");
    loadVideos()
      .then((result) => {
        if (active) setResources(result);
      })
      .catch((requestError) => {
        if (active) {
          setError(requestError.message || "Unable to load market videos.");
        }
      });
    return () => { active = false; };
  }, [loadVideos]);

  const handleRefresh = async () => {
    setRefreshing(true);
    setError("");
    try {
      const profile = await refreshMarketProfile(track);
      onProfileUpdated(profile);
      setResources(await loadVideos());
    } catch (requestError) {
      setError(requestError.message || "Unable to refresh market videos.");
    } finally {
      setRefreshing(false);
    }
  };

  const handleTranscript = async (videoId) => {
    setActiveVideo(videoId);
    setError("");
    try {
      const transcript = await getVideoTranscript(track, videoId);
      setTranscripts((current) => ({ ...current, [videoId]: transcript }));
    } catch (requestError) {
      setError(requestError.message || "Unable to load this transcript.");
    } finally {
      setActiveVideo("");
    }
  };

  const handleUpload = async (video) => {
    const file = files[video.video_id];
    if (!file || !authorized[video.video_id]) return;
    setActiveVideo(video.video_id);
    setError("");
    try {
      const result = await transcribeAuthorizedMedia(track, video.video_id, file);
      setResources(result);
      setFiles((current) => ({ ...current, [video.video_id]: null }));

      const warnings = [];
      try {
        const profile = await refreshMarketProfile(track);
        onProfileUpdated(profile);
      } catch (refreshError) {
        warnings.push(
          `Transcript saved, but roadmap topics could not be refreshed: ${refreshError.message}`,
        );
      }
      try {
        const [updatedResources, transcript] = await Promise.all([
          loadVideos(),
          getVideoTranscript(track, video.video_id),
        ]);
        setResources(updatedResources);
        setTranscripts((current) => ({
          ...current,
          [video.video_id]: transcript,
        }));
      } catch (reloadError) {
        warnings.push(
          `Transcript saved, but the updated transcript could not be displayed: ${reloadError.message}`,
        );
      }
      setError(warnings.join(" "));
    } catch (requestError) {
      setError(requestError.message || "Unable to transcribe the authorized file.");
    } finally {
      setActiveVideo("");
    }
  };

  return (
    <section className="agent-panel market-transcripts">
      <div className="agent-controls">
        <div>
          <h2>Videos and transcripts for roadmap generation</h2>
          <p className="agent-muted">
            These videos are transcript sources, not learning resources. Refreshing
            processes available authorized captions and updates roadmap topics.
          </p>
        </div>
        <button
          type="button"
          className="agent-button"
          disabled={refreshing}
          onClick={handleRefresh}
        >
          {refreshing ? "Refreshing videos..." : "Refresh videos and roadmap topics"}
        </button>
      </div>

      {error && <div className="agent-error" role="alert">{error}</div>}
      {!resources && !error && (
        <div className="agent-muted" aria-live="polite">Loading market videos...</div>
      )}
      {resources && resources.videos.length === 0 && (
        <div className="agent-muted">
          No videos are saved for this track. Refresh to search for recent videos.
        </div>
      )}
      {resources?.videos.map((video) => (
        <article className="agent-job-card" key={video.video_id}>
          <h3>
            <a href={video.url} target="_blank" rel="noreferrer">
              {video.title}
            </a>
          </h3>
          <p>{video.channel}</p>
        </article>
      ))}
    </section>
  );
}
