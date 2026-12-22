import { useEffect, useState } from "react";
import { generateAgentRoadmap, getMarketProfile, getVideoSkills } from "../services/agents";

const KEY = "careerpath-ai:market-signature";

export function marketSignature(profile, video = {}) {
  const skills = Object.keys(video).concat((profile.skills || []).map((s) => s.skill_id));
  const topics = Object.values(video).flat().concat((profile.youtube_videos || []).flatMap((v) => v.transcript_topics || []));
  return { skills: [...new Set(skills)].sort(), topics: [...new Set(topics)].sort() };
}

export async function rememberMarket(track, minutes) {
  const signature = marketSignature(await getMarketProfile(track), await getVideoSkills(track));
  localStorage.setItem(KEY, JSON.stringify({ track, minutes, ...signature }));
}

export default function RoadmapUpdate({ profile, onUpdated }) {
  const [change, setChange] = useState(null);
  const [message, setMessage] = useState("");

  useEffect(() => {
    Promise.all([getMarketProfile(profile.career_track), getVideoSkills(profile.career_track)]).then(([latest, video]) => {
      const saved = JSON.parse(localStorage.getItem(KEY) || "null");
      if (!saved || saved.track !== profile.career_track) return;
      const now = marketSignature(latest, video);
      const added = now.skills.filter((s) => !saved.skills.includes(s));
      const removed = saved.skills.filter((s) => !now.skills.includes(s));
      const topics = now.topics.filter((t) => !saved.topics.includes(t));
      if (added.length || removed.length || topics.length) {
        setChange({ added, removed, topics, minutes: saved.minutes });
      }
    }).catch(() => {});
  }, [profile.career_track]);

  async function update() {
    setMessage("Updating your roadmap…");
    try {
      const result = await generateAgentRoadmap({
        assessment_id: profile.assessment_id,
        career_track: profile.career_track,
        career_goal_title: profile.career_goal_title,
        available_study_minutes_per_day: change.minutes,
      });
      onUpdated(result.roadmap);
      await rememberMarket(profile.career_track, change.minutes);
      setChange(null);
    } catch (error) {
      setMessage(error.message);
    }
  }

  if (!change) return null;
  return (
    <section className="neon-card neon-alert" role="status">
      <h2>Market data has changed</h2>
      {change.added.length > 0 && <p>New skills: {change.added.join(", ")}</p>}
      {change.removed.length > 0 && <p>No longer requested: {change.removed.join(", ")}</p>}
      {change.topics.length > 0 && <p>{change.topics.length} new video topics</p>}
      <div className="neon-row">
        <button type="button" className="neon-button" onClick={update}>Update my roadmap</button>
        <button type="button" className="neon-link" onClick={() => setChange(null)}>Not now</button>
      </div>
      <p>{message}</p>
    </section>
  );
}
