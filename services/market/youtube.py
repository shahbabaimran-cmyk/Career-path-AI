"""Live YouTube learning-material discovery through the configured RapidAPI host."""

from __future__ import annotations

import json
import os
import re
from datetime import UTC, datetime, timedelta
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from app.agent_schemas import CareerTrack, YouTubeVideo


MAX_RESPONSE_BYTES = 3 * 1024 * 1024
VIDEO_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{11}$")


def _display_text(value: object) -> str:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        return " ".join(filter(None, (_display_text(item) for item in value))).strip()
    if isinstance(value, dict):
        for key in ("simpleText", "text", "name", "title"):
            if key in value:
                text = _display_text(value[key])
                if text:
                    return text
        if isinstance(value.get("runs"), list):
            return _display_text(value["runs"])
    return ""


def _video_records(value: object) -> list[YouTubeVideo]:
    records: list[YouTubeVideo] = []
    if isinstance(value, list):
        for item in value:
            records.extend(_video_records(item))
    elif isinstance(value, dict):
        video_id = value.get("videoId") or value.get("video_id")
        title = _display_text(value.get("title"))
        if isinstance(video_id, str) and VIDEO_ID_PATTERN.fullmatch(video_id) and title:
            channel = _display_text(value.get("channel") or value.get("author"))
            published = _display_text(
                value.get("publishedTimeText")
                or value.get("published_at")
                or value.get("publishedTime")
            )
            description = _display_text(
                value.get("descriptionSnippet") or value.get("description")
            )
            records.append(
                YouTubeVideo(
                    video_id=video_id,
                    title=title,
                    channel=channel or "Not specified",
                    url=f"https://www.youtube.com/watch?v={video_id}",
                    published_text=published or None,
                    description=description or None,
                )
            )
        for nested in value.values():
            if isinstance(nested, (dict, list)):
                records.extend(_video_records(nested))

    unique: list[YouTubeVideo] = []
    seen: set[str] = set()
    for record in records:
        if record.video_id not in seen:
            unique.append(record)
            seen.add(record.video_id)
    return unique


def _age_in_days(published_text: str | None) -> float | None:
    if not published_text:
        return None
    value = published_text.casefold().strip()
    if value in {"today", "just now"}:
        return 0
    if value == "yesterday":
        return 1
    match = re.search(
        r"\b(\d+)\s+(minute|hour|day|week|month|year)s?\s+ago\b",
        value,
    )
    if match:
        amount = int(match.group(1))
        days_per_unit = {
            "minute": 1 / 1440,
            "hour": 1 / 24,
            "day": 1,
            "week": 7,
            "month": 30.44,
            "year": 365,
        }
        return amount * days_per_unit[match.group(2)]
    try:
        published_at = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if published_at.tzinfo is None:
        published_at = published_at.replace(tzinfo=UTC)
    return max(0, (datetime.now(UTC) - published_at).total_seconds() / 86400)


def search_latest_videos(track: CareerTrack) -> tuple[list[YouTubeVideo], str]:
    """Return recent-upload learning videos without using them as market evidence."""
    api_key = os.getenv("RAPIDAPI_API_KEY", "").strip()
    if not api_key:
        return [], "not configured: RAPIDAPI_API_KEY is missing"

    host = os.getenv(
        "RAPIDAPI_YOUTUBE_HOST",
        os.getenv("RAPIDAPI_API_HOST", "youtube138.p.rapidapi.com"),
    ).strip().casefold()
    if not re.fullmatch(r"[a-z0-9-]+\.p\.rapidapi\.com", host):
        return [], "invalid YouTube RapidAPI host configuration"

    query = (
        "web development roadmap skills required tutorial"
        if track == CareerTrack.WEB_DEVELOPMENT
        else "machine learning engineer roadmap skills requirements tutorial"
    )
    cutoff_date = (datetime.now(UTC) - timedelta(days=365)).date().isoformat()
    query = f"{query} after:{cutoff_date}"
    parameters = urlencode(
        {"q": query, "hl": "en", "gl": "PK", "sort_by": "upload_date"}
    )
    request = Request(
        f"https://{host}/search/?{parameters}",
        headers={
            "User-Agent": "CareerPath-AI/0.1",
            "X-RapidAPI-Key": api_key,
            "X-RapidAPI-Host": host,
            "Accept": "application/json",
        },
    )
    try:
        with urlopen(request, timeout=10) as response:
            payload = response.read(MAX_RESPONSE_BYTES + 1)
            status_code = response.status
    except HTTPError as exc:
        if exc.code in {401, 403}:
            return [], (
                f"YouTube RapidAPI access denied (HTTP {exc.code}); "
                "check the API key and subscription"
            )
        if exc.code == 429:
            return [], "YouTube RapidAPI rate limit reached"
        return [], f"YouTube search failed with HTTP {exc.code}"
    except URLError as exc:
        return [], f"YouTube search network error ({type(exc.reason).__name__})"
    except (TimeoutError, OSError) as exc:
        return [], f"YouTube search network error ({type(exc).__name__})"
    if len(payload) > MAX_RESPONSE_BYTES:
        return [], "YouTube search response exceeded the size limit"
    try:
        decoded = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return [], "YouTube search returned invalid JSON"
    if status_code < 200 or status_code >= 300:
        return [], f"YouTube search failed with HTTP {status_code}"

    records = [
        video
        for video in _video_records(decoded)
        if (age := _age_in_days(video.published_text)) is not None and age <= 365
    ]
    records.sort(key=lambda video: _age_in_days(video.published_text) or 0)
    records = records[:8]
    return records, (
        f"refreshed from YouTube/RapidAPI; {len(records)} videos from the past year, "
        "sorted by upload date"
    )
