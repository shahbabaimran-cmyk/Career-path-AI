from types import SimpleNamespace

import pytest

from agents import video_agent as agent
from app.agent_schemas import CareerTrack, YouTubeVideo
from services.market import public_captions
from services.market.youtube_captions import CaptionSourceError

TRACK = CareerTrack.WEB_DEVELOPMENT


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setenv("TRANSCRIPT_DB_PATH", str(tmp_path / "t.sqlite3"))
    videos = [YouTubeVideo(video_id=i * 11, title=i, channel="c", url=f"https://www.youtube.com/watch?v={i * 11}") for i in "ab"]
    monkeypatch.setattr(agent, "get_cached_market_profile", lambda track: SimpleNamespace(youtube_videos=videos))
    monkeypatch.setattr(agent, "extract_learning_module", lambda *args: None)
    monkeypatch.setattr(agent, "search_videos", lambda track: [])
    monkeypatch.setattr(public_captions, "_blocked_until", 0.0)

    def not_owner(video_id):
        raise CaptionSourceError("not connected")

    monkeypatch.setattr(agent, "fetch_authorized_captions", not_owner)


def run():
    return agent.video_agent.invoke({"track": TRACK, "allow_download": True})["log"]


def test_transcript_is_saved_and_reused(monkeypatch):
    segments = [{"start_seconds": 0, "end_seconds": 2, "text": "react state"}]
    monkeypatch.setattr(agent, "fetch_public_captions", lambda video_id: ("en", segments))
    assert run()["a"].startswith("transcribed")
    assert run()["a"].startswith("transcript already saved")


@pytest.mark.parametrize("name, status", [
    ("IpBlocked", "ip_blocked"), ("RequestBlocked", "ip_blocked"),
    ("TranscriptsDisabled", "captions_disabled"), ("NoTranscriptFound", "no_transcript"),
    ("ConnectionError", "network_error"),
])
def test_each_failure_has_its_own_status(monkeypatch, name, status):
    base = OSError if name == "ConnectionError" else Exception

    class Api:
        def __init__(self, **kwargs):
            pass

        def list(self, video_id):
            raise type(name, (base,), {})()

    monkeypatch.setattr(public_captions, "YouTubeTranscriptApi", Api)
    monkeypatch.setattr(public_captions.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(agent, "ffmpeg_whisper_tool", None)
    log = agent.video_agent.invoke({"track": TRACK, "allow_download": False})["log"]
    assert log["a"].startswith(status) and log["b"].startswith(status)
    assert "No transcript" in log["Result"]


def test_failed_video_is_skipped_and_transcript_reaches_extraction(monkeypatch):
    received = []

    def captions(video_id):
        if video_id.startswith("a"):
            raise public_captions.CaptionBlockedError("blocked")
        return "en", [{"start_seconds": 0, "end_seconds": 2, "text": "react state"}]

    monkeypatch.setattr(agent, "fetch_public_captions", captions)
    monkeypatch.setattr(agent, "extract_learning_module", lambda track, video, segments, taxonomy: received.append(segments))
    log = run()
    assert log["a"].startswith("ip_blocked") and log["b"].startswith("transcribed")
    assert received[0][0]["text"] == "react state"
