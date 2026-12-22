"""Bounded Apify Google Search actor adapter for Pakistan job discovery."""

from __future__ import annotations

import json
import os
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

from app.agent_schemas import CareerTrack


DEFAULT_ACTOR_ID = "apify~google-search-scraper"
MAX_RESPONSE_BYTES = 4 * 1024 * 1024
MAX_RESULTS = 30
MAX_TOTAL_CHARGE_USD = 0.5


def _result_records(value: object) -> list[dict[str, str | None]]:
    records: list[dict[str, str | None]] = []
    seen_urls: set[str] = set()
    pending = [value]
    while pending:
        current = pending.pop()
        if isinstance(current, list):
            pending.extend(current)
            continue
        if not isinstance(current, dict):
            continue

        title = current.get("title")
        url = current.get("url") or current.get("link")
        text = current.get("description") or current.get("snippet")
        if (
            isinstance(title, str)
            and title.strip()
            and isinstance(url, str)
            and urlparse(url).scheme == "https"
            and isinstance(text, str)
            and text.strip()
            and url not in seen_urls
        ):
            records.append(
                {
                    "title": title.strip()[:300],
                    "url": url,
                    "text": text.strip()[:1200],
                    "published_at": None,
                }
            )
            seen_urls.add(url)

        pending.extend(
            item
            for item in current.values()
            if isinstance(item, (dict, list))
        )
    return records[:MAX_RESULTS]


def search_pakistan_job_results(
    track: CareerTrack,
) -> tuple[list[dict[str, str | None]], str]:
    """Run one capped Google Search scrape using the configured Apify actor."""
    api_key = os.getenv("APIFY_API_TOKEN", "").strip()
    if not api_key:
        return [], "not configured: APIFY_API_TOKEN is missing"

    actor_id = os.getenv("APIFY_JOB_SEARCH_ACTOR", DEFAULT_ACTOR_ID).strip()
    if not re.fullmatch(r"[A-Za-z0-9_~-]+", actor_id):
        return [], "invalid APIFY_JOB_SEARCH_ACTOR configuration"

    query = (
        "frontend developer jobs Pakistan React JavaScript requirements"
        if track == CareerTrack.WEB_DEVELOPMENT
        else "machine learning engineer jobs Pakistan Python requirements"
    )
    parameters = urlencode(
        {
            "timeout": 60,
            "maxItems": MAX_RESULTS,
            "maxTotalChargeUsd": MAX_TOTAL_CHARGE_USD,
            "clean": "true",
            "format": "json",
        }
    )
    payload = json.dumps(
        {
            "queries": query,
            "maxPagesPerQuery": 1,
            "countryCode": "pk",
            "languageCode": "en",
            "includeUnfilteredResults": False,
            "mobileResults": False,
        }
    ).encode("utf-8")
    request = Request(
        f"https://api.apify.com/v2/acts/{actor_id}/run-sync-get-dataset-items?{parameters}",
        data=payload,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "CareerPath-AI/0.1",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=70) as response:
            body = response.read(MAX_RESPONSE_BYTES + 1)
            status_code = response.status
    except HTTPError as exc:
        return [], f"Apify returned HTTP {exc.code}"
    except (URLError, TimeoutError, OSError) as exc:
        return [], f"Apify network error ({type(exc).__name__})"

    if len(body) > MAX_RESPONSE_BYTES:
        return [], "Apify response exceeded the size limit"
    if not 200 <= status_code < 300:
        return [], f"Apify returned HTTP {status_code}"
    try:
        decoded = json.loads(body)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return [], "Apify returned invalid JSON"
    records = _result_records(decoded)
    return records, f"Apify returned {len(records)} source-backed results"
