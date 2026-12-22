"""Read the public captions of a YouTube video (no owner login needed)."""
import re

from youtube_transcript_api import YouTubeTranscriptApi

from services.market.youtube_captions import CaptionSourceError

VIDEO_ID = re.compile(r"(?:v=|youtu\.be/|shorts/|embed/|live/|^)([A-Za-z0-9_-]{11})(?![A-Za-z0-9_-])")


def video_id_from(value: str) -> str:
    match = VIDEO_ID.search(value.strip())
    if not match:
        raise CaptionSourceError("That is not a valid YouTube link.")
    return match.group(1)


def fetch_public_captions(video_id: str) -> tuple[str, list[dict]]:
    """Return (language_code, segments). English, Urdu or Hindi preferred."""
    try:
        available = YouTubeTranscriptApi().list(video_id)
        try:
            chosen = available.find_transcript(["en", "en-US", "en-GB", "ur", "hi"])
        except Exception:
            chosen = next(iter(available))
        fetched = chosen.fetch()
        segments = [
            {"start_seconds": s.start, "end_seconds": s.start + s.duration, "text": s.text}
            for s in fetched
        ]
    except Exception as exc:  # library raises many types, including network errors
        raise CaptionSourceError(
            f"No public captions could be read ({type(exc).__name__}). Try another video or upload the media file."
        ) from exc
    if not segments:
        raise CaptionSourceError("This video has no captions.")
    return fetched.language_code, segments
