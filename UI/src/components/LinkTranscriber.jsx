import { useState } from "react";
import { getPublicTranscript } from "../services/agents";
import "../styles/neon.css";

export default function LinkTranscriber() {
  const [url, setUrl] = useState("");
  const [result, setResult] = useState(null);
  const [status, setStatus] = useState("");

  async function run(event) {
    event.preventDefault();
    setResult(null);
    setStatus("Getting transcript…");
    try {
      setResult(await getPublicTranscript(url));
      setStatus("");
    } catch (error) {
      setStatus(error.message);
    }
  }

  function download() {
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([result.text], { type: "text/plain" }));
    link.download = `transcript-${result.video_id}.txt`;
    link.click();
    URL.revokeObjectURL(link.href);
  }

  return (
    <section className="neon-card neon-transcriber">
      <h2>Transcribe a YouTube video</h2>
      <form onSubmit={run}>
        <input required aria-label="YouTube link" placeholder="Paste a YouTube link" value={url} onChange={(e) => setUrl(e.target.value)} />
        <button className="neon-button" type="submit">Get transcript</button>
      </form>
      <p role="status">{status}</p>
      {result && (
        <>
          <button type="button" className="neon-button" onClick={download}>Download .txt</button>
          <pre>{result.text}</pre>
        </>
      )}
    </section>
  );
}
