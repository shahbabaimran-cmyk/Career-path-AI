"""Optional RapidAPI web-search adapter for discovering Pakistan job URLs."""

from __future__ import annotations

import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
from urllib.request import Request, urlopen

from app.agent_schemas import CareerTrack


MAX_RESPONSE_BYTES = 2 * 1024 * 1024


def _result_urls(value: object) -> list[str]:
    found: list[str] = []
    if isinstance(value, list):
        for item in value:
            found.extend(_result_urls(item))
    elif isinstance(value, dict):
        candidate = next(
            (
                value.get(key)
                for key in ("url", "link", "href")
                if isinstance(value.get(key), str)
            ),
            None,
        )
        if candidate:
            found.append(candidate)
        for nested in value.values():
            if isinstance(nested, (dict, list)):
                found.extend(_result_urls(nested))
    return found


def search_pakistan_job_urls(track: CareerTrack) -> tuple[list[str], str]:
    """Query a configured RapidAPI search endpoint; only Mustakbil URLs are used."""
    host = os.getenv("RAPIDAPI_SEARCH_HOST", "").strip().casefold()
    endpoint = os.getenv("RAPIDAPI_SEARCH_ENDPOINT", "").strip()
    if not host and not endpoint:
        return [], "not configured; using the permitted Mustakbil listing scraper"
    if not host or not endpoint:
        return [], "configuration incomplete; using the permitted Mustakbil listing scraper"

    api_key = os.getenv("RAPIDAPI_API_KEY", "").strip()
    if not api_key:
        return [], "RAPIDAPI_API_KEY missing; using the permitted Mustakbil listing scraper"

    parsed = urlparse(endpoint)
    if (
        parsed.scheme != "https"
        or parsed.hostname != host
        or not host.endswith(".p.rapidapi.com")
    ):
        return [], "invalid RapidAPI search host or endpoint; using the permitted Mustakbil listing scraper"

    query_field = os.getenv("RAPIDAPI_SEARCH_QUERY_PARAM", "q").strip() or "q"
    track_label = (
        "web development developer"
        if track == CareerTrack.WEB_DEVELOPMENT
        else "machine learning artificial intelligence engineer"
    )
    query = f"{track_label} jobs Pakistan site:mustakbil.com/jobs/job"
    query_items = parse_qsl(parsed.query, keep_blank_values=True)
    query_items.append((query_field, query))
    request_url = urlunparse(parsed._replace(query=urlencode(query_items)))
    request = Request(
        request_url,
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
        return [], f"search API returned HTTP {exc.code}; using the permitted Mustakbil listing scraper"
    except (URLError, TimeoutError, OSError):
        return [], "search API request failed; using the permitted Mustakbil listing scraper"

    if len(payload) > MAX_RESPONSE_BYTES:
        return [], "search API response exceeded the size limit; using the permitted Mustakbil listing scraper"
    try:
        decoded = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return [], "search API returned invalid JSON; using the permitted Mustakbil listing scraper"
    if status_code < 200 or status_code >= 300:
        return [], f"search API returned HTTP {status_code}; using the permitted Mustakbil listing scraper"

    urls: list[str] = []
    seen: set[str] = set()
    for candidate in _result_urls(decoded):
        result = urlparse(candidate)
        if (
            result.scheme == "https"
            and result.hostname in {"www.mustakbil.com", "mustakbil.com"}
            and result.path.startswith("/jobs/job/")
            and candidate not in seen
        ):
            urls.append(candidate)
            seen.add(candidate)
    return urls, f"configured search API returned {len(urls)} Mustakbil job links"
