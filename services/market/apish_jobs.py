"""API.SH Bayt adapter for Pakistan job listings."""

from __future__ import annotations

import html
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

from app.agent_schemas import CareerTrack


API_BASE_URL = "https://api.api.sh"
MAX_RESPONSE_BYTES = 4 * 1024 * 1024
MAX_JOB_DETAILS = 5
MAX_RESULTS = 30
MAX_TEXT_CHARS = 20000


def _clean_text(value: object) -> str:
    text = html.unescape(str(value or ""))
    text = re.sub(r"<[^>]*>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _clean_description(value: object) -> str:
    text = html.unescape(str(value or ""))
    text = re.sub(r"(?i)<br\s*/?>|</(?:p|li|div|h[1-6])\s*>", "\n", text)
    text = re.sub(r"<[^>]*>", " ", text)
    lines = [re.sub(r"\s+", " ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def _bayt_url(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    parsed = urlparse(value)
    host = (parsed.hostname or "").casefold()
    if parsed.scheme != "https" or not (
        host == "bayt.com" or host.endswith(".bayt.com")
    ):
        return None
    return value


def _get_json(
    path: str,
    parameters: dict[str, str],
    api_key: str,
) -> tuple[dict[str, object] | None, str | None, int]:
    request = Request(
        f"{API_BASE_URL}{path}?{urlencode(parameters)}",
        headers={
            "x-api-key": api_key,
            "Accept": "application/json",
            "User-Agent": "CareerPath-AI/0.1",
        },
        method="GET",
    )
    try:
        with urlopen(request, timeout=20) as response:
            body = response.read(MAX_RESPONSE_BYTES + 1)
            status_code = response.status
    except HTTPError as exc:
        return None, f"HTTP {exc.code}", 0
    except (URLError, TimeoutError, OSError) as exc:
        return None, f"network error ({type(exc).__name__})", 0

    if len(body) > MAX_RESPONSE_BYTES:
        return None, "response exceeded the size limit", 0
    if not 200 <= status_code < 300:
        return None, f"HTTP {status_code}", 0
    try:
        decoded = json.loads(body)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None, "response was invalid JSON", 0
    if not isinstance(decoded, dict):
        return None, "response was not a JSON object", 0
    if decoded.get("success") is False:
        return None, "provider reported an unsuccessful request", 0

    credits = decoded.get("credits_used")
    credits_used = credits if isinstance(credits, int) and not isinstance(credits, bool) else 0
    return decoded, None, max(credits_used, 0)


def _string_list(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    return [text for item in value if (text := _clean_text(item))]


def _search_jobs(value: object) -> list[dict[str, object]]:
    if not isinstance(value, list):
        return []
    records: list[dict[str, object]] = []
    seen_urls: set[str] = set()
    for item in value[:MAX_RESULTS]:
        if not isinstance(item, dict):
            continue
        url = _bayt_url(item.get("url"))
        title = _clean_text(item.get("title"))
        if not title or not url or url in seen_urls:
            continue

        tags = _string_list(item.get("tags"))
        summary = _clean_text(item.get("summary"))
        locations = _string_list(item.get("locations"))
        text_parts = [summary]
        if tags:
            text_parts.append("Skills and tags: " + ", ".join(tags))
        records.append(
            {
                "title": title[:300],
                "company": _clean_text(item.get("company")) or "Not specified",
                "location": ", ".join(locations) or "Pakistan",
                "url": url,
                "published_at": item.get("posted_at"),
                "text": "\n".join(part for part in text_parts if part)[:MAX_TEXT_CHARS],
                "detailed": False,
                "expired": False,
            }
        )
        seen_urls.add(url)
    return records


def _detail_text(value: dict[str, object]) -> str:
    description = _clean_description(
        value.get("description") or value.get("description_html")
    )
    parts = [description]
    for label, field in (
        ("Skills", "skills"),
        ("Experience", "experience"),
        ("Education", "education"),
        ("Employment type", "employment_type"),
        ("Industry", "industry"),
    ):
        detail = value.get(field)
        if isinstance(detail, list):
            detail_text = ", ".join(_string_list(detail))
        elif isinstance(detail, dict):
            detail_text = ", ".join(
                f"{_clean_text(key)}: {_clean_text(item)}"
                for key, item in detail.items()
                if _clean_text(item)
            )
        else:
            detail_text = _clean_text(detail)
        if detail_text:
            parts.append(f"{label}: {detail_text}")
    return "\n".join(part for part in parts if part)[:MAX_TEXT_CHARS]


def _detail_targets(
    records: list[dict[str, object]],
    track: CareerTrack,
) -> list[dict[str, object]]:
    terms = (
        ("web", "frontend", "front-end", "full stack", "react", "javascript", "node")
        if track == CareerTrack.WEB_DEVELOPMENT
        else (
            "machine learning",
            "artificial intelligence",
            "data scientist",
            "data science",
            "deep learning",
            "nlp",
            "computer vision",
            "pytorch",
            "tensorflow",
        )
    )
    return [
        record
        for record in records
        if any(term in f"{record['title']} {record['text']}".casefold() for term in terms)
    ][:MAX_JOB_DETAILS]


def _fetch_detail(
    record: dict[str, object],
    api_key: str,
) -> tuple[dict[str, object], dict[str, object] | None, str | None, int]:
    payload, error, credits = _get_json(
        "/bayt/v1/job",
        {"url": str(record["url"])},
        api_key,
    )
    return record, payload, error, credits


def search_pakistan_job_results(
    track: CareerTrack,
) -> tuple[list[dict[str, object]], str]:
    """Search recent Pakistan Bayt postings and enrich a bounded number of ads."""
    api_key = os.getenv("APISH_KEY", "").strip()
    if not api_key:
        return [], "API.SH Bayt not configured: APISH_KEY is missing"

    query = (
        "web developer"
        if track == CareerTrack.WEB_DEVELOPMENT
        else "machine learning"
    )
    search_payload, error, credits_used = _get_json(
        "/bayt/v1/search",
        {
            "q": query,
            "country": "pakistan",
            "sort": "date",
            "posted_within": "30d",
            "page": "1",
        },
        api_key,
    )
    if error or search_payload is None:
        return [], f"API.SH Bayt search failed: {error or 'empty response'}"

    records = _search_jobs(search_payload.get("jobs"))
    detail_targets = _detail_targets(records, track)
    detail_failures = 0
    with ThreadPoolExecutor(max_workers=min(len(detail_targets), 5) or 1) as pool:
        futures = [
            pool.submit(_fetch_detail, record, api_key)
            for record in detail_targets
        ]
        for future in as_completed(futures):
            record, detail, detail_error, detail_credits = future.result()
            credits_used += detail_credits
            if detail_error or detail is None:
                detail_failures += 1
                continue
            if detail.get("expired") is True:
                record["expired"] = True
                continue
            description = _detail_text(detail)
            if description:
                record["text"] = description
                record["raw_description"] = _clean_description(
                    detail.get("description") or detail.get("description_html")
                )
                record["title"] = _clean_text(detail.get("title")) or record["title"]
                record["company"] = (
                    _clean_text(detail.get("company")) or record["company"]
                )
                record["published_at"] = (
                    detail.get("date_posted") or record["published_at"]
                )
                detail_locations = _string_list(detail.get("locations"))
                if detail_locations:
                    record["location"] = ", ".join(detail_locations)
                record["detailed"] = True

    detailed_count = sum(bool(record["detailed"]) for record in records)
    status = (
        f"API.SH Bayt returned {len(records)} Pakistan listings; "
        f"retrieved {detailed_count} full descriptions; {credits_used} credits used"
    )
    if detail_failures:
        status += f"; {detail_failures} detail lookup(s) failed"
    return records, status
