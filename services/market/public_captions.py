"""Public YouTube captions, with one error type per failure cause."""
import re
import time

import requests
from youtube_transcript_api import YouTubeTranscriptApi

from services.market.youtube_captions import CaptionSourceError

VIDEO_ID = re.compile(r"(?:v=|youtu\.be/|shorts/|embed/|live/|^)([A-Za-z0-9_-]{11})(?![A-Za-z0-9_-])")
BLOCK_COOLDOWN_SECONDS = 15 * 60
_blocked_until = 0.0


class CaptionError(CaptionSourceError):
    code = "unavailable"


class CaptionBlockedError(CaptionError):
    """YouTube refused this connection. No retry, proxy or cookie workaround."""
    code = "ip_blocked"


class CaptionDisabledError(CaptionError):
    code = "captions_disabled"


class NoCaptionsError(CaptionError):
    code = "no_transcript"


class CaptionNetworkError(CaptionError):
    code = "network_error"


ERRORS = {
    "IpBlocked": (CaptionBlockedError, "YouTube is blocking this IP address."),
    "RequestBlocked": (CaptionBlockedError, "YouTube is blocking requests from this connection."),
    "TranscriptsDisabled": (CaptionDisabledError, "The video has captions disabled."),
    "NoTranscriptFound": (NoCaptionsError, "The video has no transcript."),
    "StopIteration": (NoCaptionsError, "The video has no transcript."),
}


class _Session(requests.Session):
    def request(self, *args, **kwargs):
        kwargs.setdefault("timeout", 20)
        return super().request(*args, **kwargs)


def video_id_from(value: str) -> str:
    match = VIDEO_ID.search(value.strip())
    if not match:
        raise CaptionError("That is not a valid YouTube link.")
    return match.group(1)


def fetch_public_captions(video_id: str) -> tuple[str, list[dict]]:
    """Return (language, timestamped segments). Stops asking for a while after a block."""
    global _blocked_until
    if time.monotonic() < _blocked_until:
        raise CaptionBlockedError("Skipped: YouTube blocked this connection a few minutes ago.")
    for attempt in range(3):
        try:
            available = YouTubeTranscriptApi(http_client=_Session()).list(video_id)
            try:
                chosen = available.find_transcript(["en", "en-US", "en-GB", "ur", "hi"])
            except Exception as exc:
                if type(exc).__name__ != "NoTranscriptFound":
                    raise
                chosen = next(iter(available))
            fetched = chosen.fetch()
            break
        except Exception as exc:
            name = type(exc).__name__
            if isinstance(exc, OSError) or name == "YouTubeRequestFailed":
                if attempt < 2:
                    time.sleep(attempt + 1)
                    continue
                raise CaptionNetworkError(f"Could not reach YouTube ({name}).") from exc
            kind, message = ERRORS.get(name, (CaptionError, f"Captions could not be read ({name})."))
            if kind is CaptionBlockedError:
                _blocked_until = time.monotonic() + BLOCK_COOLDOWN_SECONDS
            raise kind(message) from exc
    segments = []
    for snippet in fetched:
        text = " ".join(re.sub(r"\[[^\]]*\]", " ", snippet.text).split())
        if text:
            segments.append({"start_seconds": snippet.start,
                             "end_seconds": snippet.start + snippet.duration, "text": text})
    if not segments:
        raise NoCaptionsError("The transcript is empty.")
    return fetched.language_code, segments
