"""Run every transcription stage for real and report PASS or FAIL.

python check_pipeline.py [audio_file] [youtube_video_id]
"""
import os
import sys
import tempfile
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()
work = tempfile.TemporaryDirectory()
os.environ["TRANSCRIPT_DB_PATH"] = str(Path(work.name) / "check.sqlite3")  # your data is not touched

from agents.market_intelligence import SKILLS
from app.agent_schemas import CareerTrack, YouTubeVideo
from services.market import transcript_store as store
from services.market.audio_extraction import extract_audio_chunks
from services.market.public_captions import fetch_public_captions
from services.market.transcript_extraction import extract_learning_module
from services.market.whisper_transcription import transcribe_audio_chunks

audio = Path(sys.argv[1] if len(sys.argv) > 1 else "tests/samples/jfk.flac")
video_id = sys.argv[2] if len(sys.argv) > 2 else "aircAruvnKk"
track = CareerTrack.WEB_DEVELOPMENT
sample = YouTubeVideo(video_id="samplefile1", title=audio.name, channel="Test sample",
                      url="https://www.youtube.com/watch?v=samplefile1")


def stage(name, action):
    try:
        result = action()
        print(f"PASS  {name}")
        return result
    except Exception as exc:
        print(f"FAIL  {name}: {type(exc).__name__}: {exc}")


stage("YouTube public captions", lambda: fetch_public_captions(video_id))
chunks = stage("FFmpeg chunking", lambda: extract_audio_chunks(audio, Path(work.name) / "audio", authorized=True))
heard = chunks and stage("Groq Whisper", lambda: transcribe_audio_chunks(chunks))
if heard:
    print("      Heard:", heard.text[:200])
    stage("Store transcript", lambda: store.save_transcript(
        track, sample, source="local_sample", language=heard.language,
        transcript_text=heard.text, segments=heard.segments))
    stage("Groq skill extraction", lambda: extract_learning_module(track, sample, heard.segments, list(SKILLS[track])))
else:
    print("SKIP  Store transcript and skill extraction (no transcript)")
work.cleanup()
