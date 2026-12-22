import { useEffect, useState } from "react";
import { getVideoSkills, runVideoAgent } from "../services/agents";
import "../styles/neon.css";

export default function VideoAgent({ track }) {
  const [allow, setAllow] = useState(false);
  const [log, setLog] = useState({});
  const [skills, setSkills] = useState({});
  const [status, setStatus] = useState("");

  useEffect(() => {
    getVideoSkills(track).then(setSkills).catch(() => {});
  }, [track]);

  async function run() {
    setStatus("Agent is working. This can take a few minutes…");
    try {
      const result = await runVideoAgent(track, allow);
      setLog(result.log);
      setSkills(result.skills);
      setStatus("Done. Generate your roadmap to use these skills.");
    } catch (error) {
      setStatus(error.message);
    }
  }

  return (
    <section className="neon-card neon-transcriber">
      <h2>Video agent</h2>
      <p>Finds videos, transcribes them and extracts skills for your roadmap.</p>
      <label>
        <input type="checkbox" checked={allow} onChange={(e) => setAllow(e.target.checked)} /> If a video has no captions, download its audio. I am allowed to use these videos this way.
      </label>
      <p><button type="button" className="neon-button" onClick={run}>Run video agent</button></p>
      <p role="status">{status}</p>
      {Object.entries(log).map(([title, step]) => <p key={title}><strong>{title}</strong>: {step}</p>)}
      {Object.entries(skills).map(([skill, topics]) => <p key={skill}><strong>{skill}</strong>: {topics.join("; ")}</p>)}
    </section>
  );
}
