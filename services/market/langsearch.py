"""LangSearch adapter for current, source-backed Pakistan job listings."""

from __future__ import annotations

import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from app.agent_schemas import CareerTrack


ENDPOINT = "https://api.langsearch.com/v1/web-search"
MAX_RESPONSE_BYTES = 4 * 1024 * 1024
MAX_RESULT_TEXT_CHARS = 3000


def _result_records(value: object) -> list[dict[str, str | None]]:
    if not isinstance(value, dict):
        return []
    data = value.get("data")
    pages = data.get("webPages") if isinstance(data, dict) else None
    results = pages.get("value") if isinstance(pages, dict) else None
    if not isinstance(results, list):
        return []

    records: list[dict[str, str | None]] = []
    seen_urls: set[str] = set()
    for result in results:
        if not isinstance(result, dict):
            continue
        url = result.get("url")
        if not isinstance(url, str) or urlparse(url).scheme != "https":
            continue
        if url in seen_urls:
            continue
        title = result.get("name")
        text = result.get("text") or result.get("snippet")
        if not isinstance(title, str) or not title.strip():
            continue
        if not isinstance(text, str) or not text.strip():
            continue
        records.append(
            {
                "title": title.strip()[:300],
                "url": url,
                "text": text.strip()[:MAX_RESULT_TEXT_CHARS],
                "published_at": (
                    result.get("datePublished")
                    if isinstance(result.get("datePublished"), str)
                    else None
                ),
            }
        )
        seen_urls.add(url)
    return records


def search_pakistan_job_results(
    track: CareerTrack,
) -> tuple[list[dict[str, str | None]], str]:
    """Search recent Pakistan job postings and retain their source text and URLs."""
    api_key = os.getenv("LANGSEARCH_API_KEY", "").strip()
    if not api_key:
        return [], "not configured: LANGSEARCH_API_KEY is missing"

    query = (
        "recent frontend and full stack developer job postings in Pakistan "
        "with listed skills and requirements"
        if track == CareerTrack.WEB_DEVELOPMENT
        else "recent machine learning and AI engineer job postings in Pakistan "
        "with listed skills and requirements"
    )
    payload = json.dumps(
        {
            "query": query,
            "count": 10,
            "freshness": "oneYear",
            "contents": {
                "text": {"maxCharacters": MAX_RESULT_TEXT_CHARS},
                "highlights": True,
            },
        }
    ).encode("utf-8")
    request = Request(
        ENDPOINT,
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
        with urlopen(request, timeout=20) as response:
            body = response.read(MAX_RESPONSE_BYTES + 1)
            status_code = response.status
    except HTTPError as exc:
        return [], f"LangSearch returned HTTP {exc.code}"
    except (URLError, TimeoutError, OSError) as exc:
        return [], f"LangSearch network error ({type(exc).__name__})"

    if len(body) > MAX_RESPONSE_BYTES:
        return [], "LangSearch response exceeded the size limit"
    if not 200 <= status_code < 300:
        return [], f"LangSearch returned HTTP {status_code}"
    try:
        decoded = json.loads(body)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return [], "LangSearch returned invalid JSON"
    records = _result_records(decoded)
    return records, f"LangSearch returned {len(records)} source-backed results"


def search_skill_documentation(
    skill_name: str,
    track: CareerTrack,
) -> tuple[list[dict[str, str | None]], str]:
    """Search for independent technical documentation for one observed skill."""
    api_key = os.getenv("LANGSEARCH_API_KEY", "").strip()
    if not api_key:
        return [], "not configured: LANGSEARCH_API_KEY is missing"

    query = (
        f"{skill_name} official documentation {track.value} technical reference"
    )
    payload = json.dumps(
        {
            "query": query,
            "count": 8,
            "contents": {
                "text": {"maxCharacters": 1200},
                "highlights": True,
            },
        }
    ).encode("utf-8")
    request = Request(
        ENDPOINT,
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
        with urlopen(request, timeout=20) as response:
            body = response.read(MAX_RESPONSE_BYTES + 1)
            status_code = response.status
    except HTTPError as exc:
        return [], f"LangSearch returned HTTP {exc.code}"
    except (URLError, TimeoutError, OSError) as exc:
        return [], f"LangSearch network error ({type(exc).__name__})"

    if len(body) > MAX_RESPONSE_BYTES:
        return [], "LangSearch response exceeded the size limit"
    if not 200 <= status_code < 300:
        return [], f"LangSearch returned HTTP {status_code}"
    try:
        decoded = json.loads(body)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return [], "LangSearch returned invalid JSON"
    records = _result_records(decoded)
    return records, f"LangSearch returned {len(records)} documentation results"
