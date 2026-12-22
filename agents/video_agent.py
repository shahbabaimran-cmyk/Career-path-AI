"""LangGraph agent: discover videos -> transcribe (captions, else FFmpeg + Whisper) -> extract skills."""
import tempfile
from pathlib import Path
from typing import TypedDict

from langchain_core.tools import tool
from langgraph.graph import END, START, StateGraph

from agents.market_intelligence import SKILLS
from app.agent_schemas import CareerTrack, YouTubeVideo
from services.market import transcript_store as store
from services.market.audio_extraction import extract_audio_chunks
from services.market.cache import get_cached_market_profile, refresh_cached_market_profile
from services.market.public_captions import fetch_public_captions
from services.market.transcript_extraction import extract_learning_module
from services.market.whisper_transcription import transcribe_audio_chunks


@tool
def youtube_captions_tool(video_id: str) -> dict:
    """Read a video's public captions."""
    language, segments = fetch_public_captions(video_id)
    return {"source": "youtube_public_captions", "language": language, "segments": segments}


@tool
def ffmpeg_whisper_tool(url: str) -> dict:
    """Download a video's audio, split it with FFmpeg and transcribe it with Whisper."""
    from yt_dlp import YoutubeDL

    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        options = {"format": "bestaudio/best", "outtmpl": str(root / "source.%(ext)s"),
                   "quiet": True, "noplaylist": True, "max_filesize": 100_000_000}
        with YoutubeDL(options) as downloader:
            downloader.download([url])
        source = next(root.glob("source.*"))
        chunks = extract_audio_chunks(source, root / "audio", authorized=True)
        result = transcribe_audio_chunks(chunks)
    return {"source": "ffmpeg_whisper", "language": result.language, "segments": result.segments}


def search_videos(track: CareerTrack) -> list[YouTubeVideo]:
    """Search YouTube directly when the market data has no saved videos."""
    from yt_dlp import YoutubeDL

    topic = "web developer" if track == CareerTrack.WEB_DEVELOPMENT else "machine learning engineer"
    with YoutubeDL({"quiet": True, "extract_flat": True}) as downloader:
        found = downloader.extract_info(f"ytsearch3:{topic} roadmap skills", download=False)
    return [
        YouTubeVideo(video_id=item["id"], title=item["title"],
                     channel=item.get("channel") or item.get("uploader") or "Unknown creator",
                     url=f"https://www.youtube.com/watch?v={item['id']}")
        for item in found["entries"]
    ]


class State(TypedDict, total=False):
    track: CareerTrack
    allow_download: bool
    videos: list
    log: dict


def discover(state: State) -> State:
    track = state["track"]
    log: dict = {}
    videos = []
    try:
        profile = get_cached_market_profile(track) or refresh_cached_market_profile(track)
        videos = profile.youtube_videos[:3]
    except Exception as exc:
        log["Market data"] = f"failed: {exc}"
    if not videos:
        try:
            videos = search_videos(track)
        except Exception as exc:
            log["Video search"] = f"failed: {exc}"
    if not videos:
        log.setdefault("Video search", "no videos found")
    return {"videos": videos, "log": log}


def transcribe(state: State) -> State:
    log = dict(state["log"])
    for video in state["videos"]:
        record = store.get_transcript(state["track"], video.video_id)
        if record and record.get("transcript_text"):
            log[video.title] = "transcript already saved"
            continue
        try:
            try:
                data = youtube_captions_tool.invoke({"video_id": video.video_id})
            except Exception:
                if not state["allow_download"]:
                    raise
                data = ffmpeg_whisper_tool.invoke({"url": str(video.url)})
            store.save_transcript(
                state["track"], video, source=data["source"], language=data["language"],
                transcript_text=" ".join(str(s["text"]) for s in data["segments"]),
                segments=data["segments"],
            )
            log[video.title] = f"transcribed ({data['source']})"
        except Exception as exc:  # one bad video must not stop the run
            log[video.title] = f"failed: {exc}"
    return {"log": log}


def extract(state: State) -> State:
    log = dict(state["log"])
    for video in state["videos"]:
        record = store.get_transcript(state["track"], video.video_id)
        if not record or not record.get("segments"):
            continue
        try:
            module = extract_learning_module(
                state["track"], video, record["segments"], list(SKILLS[state["track"]])
            )
            if module:
                store.save_learning_modules(state["track"], video.video_id, [module])
                log[video.title] += f"; {len(module.skills_taught)} skills found"
            else:
                log[video.title] += "; no skills found"
        except Exception as exc:
            log[video.title] += f"; extraction failed: {exc}"
    return {"log": log}


def video_skill_topics(track: CareerTrack) -> dict[str, list[str]]:
    """Skills and topics the agent has extracted from transcripts."""
    found: dict[str, list[str]] = {}
    for module in store.list_learning_modules(track):
        for match in module.skills_taught:
            topics = found.setdefault(match.skill_id, [])
            for claim in [*module.main_topics, *module.technical_concepts]:
                if claim.text not in topics and len(topics) < 2:
                    topics.append(claim.text)
    return found


_graph = StateGraph(State)
for _name, _node in (("discover", discover), ("transcribe", transcribe), ("extract", extract)):
    _graph.add_node(_name, _node)
_graph.add_edge(START, "discover")
_graph.add_edge("discover", "transcribe")
_graph.add_edge("transcribe", "extract")
_graph.add_edge("extract", END)
video_agent = _graph.compile()
