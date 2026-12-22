"""Download caption tracks through YouTube's authorized Data API."""

from __future__ import annotations

import html
import json
import os
import re
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from services.market.youtube_oauth import (
    YouTubeAuthorizationRequiredError,
    get_youtube_access_token,
)


MAX_CAPTION_BYTES = 4 * 1024 * 1024
VIDEO_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{11}$")
_TIMESTAMP_PATTERN = re.compile(
    r"^(?:(?P<hours>\d{2}):)?(?P<minutes>\d{2}):"
    r"(?P<seconds>\d{2})(?:\.(?P<milliseconds>\d{1,3}))?$"
)


class CaptionSourceError(RuntimeError):
    """A caption track could not be listed or downloaded with authorized access."""


@dataclass(frozen=True)
class CaptionDocument:
    language: str | None
    segments: list[dict[str, float | str]]
    source: str = "youtube_data_api"

    @property
    def text(self) -> str:
        return " ".join(str(segment["text"]) for segment in self.segments)


def _seconds(value: str) -> float:
    match = _TIMESTAMP_PATTERN.fullmatch(value.strip())
    if not match:
        raise CaptionSourceError("Caption contains an invalid timestamp.")
    hours = int(match.group("hours") or 0)
    minutes = int(match.group("minutes"))
    seconds = int(match.group("seconds"))
    if minutes > 59 or seconds > 59:
        raise CaptionSourceError("Caption contains an out-of-range timestamp.")
    milliseconds = int((match.group("milliseconds") or "0").ljust(3, "0"))
    return hours * 3600 + minutes * 60 + seconds + milliseconds / 1000


def parse_webvtt(value: str, language: str | None = None) -> CaptionDocument:
    lines = value.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    segments: list[dict[str, float | str]] = []
    index = 0
    while index < len(lines):
        if "-->" not in lines[index]:
            index += 1
            continue
        start_text, end_text = lines[index].split("-->", maxsplit=1)
        end_values = end_text.strip().split()
        if not end_values:
            raise CaptionSourceError("Caption cue is missing its end timestamp.")
        end_text = end_values[0]
        start = _seconds(start_text)
        end = _seconds(end_text)
        if end < start:
            raise CaptionSourceError("Caption cue ends before it starts.")
        index += 1
        text_lines: list[str] = []
        while index < len(lines) and lines[index].strip():
            text_lines.append(lines[index])
            index += 1
        text = html.unescape(re.sub(r"<[^>]+>", "", " ".join(text_lines)))
        text = re.sub(r"\s+", " ", text).strip()
        if not text:
            continue
        if segments and segments[-1]["text"] == text:
            segments[-1]["end_seconds"] = max(
                float(segments[-1]["end_seconds"]),
                end,
            )
        else:
            segments.append(
                {
                    "start_seconds": start,
                    "end_seconds": end,
                    "text": text,
                }
            )
    return CaptionDocument(language=language, segments=segments)


def _request(url: str, token: str) -> bytes:
    request = Request(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json, text/vtt, application/octet-stream",
            "User-Agent": "CareerPath-AI/0.1",
        },
    )
    try:
        with urlopen(request, timeout=15) as response:
            payload = response.read(MAX_CAPTION_BYTES + 1)
    except HTTPError as exc:
        if exc.code in {401, 403}:
            raise CaptionSourceError(
                "YouTube denied caption access; the OAuth user must be allowed "
                "to edit this video's captions."
            ) from exc
        if exc.code == 404:
            raise CaptionSourceError("YouTube reported that no caption track is available.") from exc
        raise CaptionSourceError(
            f"YouTube caption request failed with HTTP {exc.code}."
        ) from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise CaptionSourceError(
            f"YouTube caption request failed ({type(exc).__name__})."
        ) from exc
    if len(payload) > MAX_CAPTION_BYTES:
        raise CaptionSourceError("YouTube caption response exceeded the size limit.")
    return payload


def fetch_authorized_captions(video_id: str) -> CaptionDocument:
    """Fetch captions only when an OAuth credential can download the track."""
    if not VIDEO_ID_PATTERN.fullmatch(video_id):
        raise CaptionSourceError("The YouTube video ID is invalid.")

    try:
        token = get_youtube_access_token()
    except YouTubeAuthorizationRequiredError as exc:
        raise CaptionSourceError(str(exc)) from exc

    parameters = urlencode(
        {
            "part": "snippet",
            "videoId": video_id,
            **(
                {"key": os.getenv("YOUTUBE_DATA_API_KEY", "").strip()}
                if os.getenv("YOUTUBE_DATA_API_KEY", "").strip()
                else {}
            ),
        }
    )
    listing = _request(
        f"https://youtube.googleapis.com/youtube/v3/captions?{parameters}",
        token,
    )
    try:
        decoded = json.loads(listing)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CaptionSourceError("YouTube returned invalid caption metadata.") from exc

    items = decoded.get("items", []) if isinstance(decoded, dict) else []
    candidates = [
        item
        for item in items
        if isinstance(item, dict)
        and isinstance(item.get("id"), str)
        and isinstance(item.get("snippet"), dict)
    ]
    candidates.sort(
        key=lambda item: (
            not str(item["snippet"].get("language") or "")
            .casefold()
            .startswith(("en", "ur")),
            item["snippet"].get("trackKind") == "ASR",
        )
    )
    if not candidates:
        raise CaptionSourceError("No downloadable caption tracks are available.")

    caption = candidates[0]
    track_id = caption["id"]
    downloaded = _request(
        "https://youtube.googleapis.com/youtube/v3/captions/"
        + track_id
        + "?"
        + urlencode({"tfmt": "vtt"}),
        token,
    )
    try:
        webvtt = downloaded.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise CaptionSourceError("YouTube returned captions in an unsupported encoding.") from exc

    document = parse_webvtt(webvtt, caption["snippet"].get("language"))
    if not document.segments:
        raise CaptionSourceError("The downloaded caption track contained no text.")
    return document
