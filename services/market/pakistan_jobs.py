"""Polite scraper for public Pakistan job listings on Mustakbil.com."""

from __future__ import annotations

import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser
from urllib.request import Request, urlopen


BASE_URL = "https://www.mustakbil.com"
LISTING_PATHS = (
    "/jobs/pakistan/information-technology",
    "/jobs/pakistan/online",
    "/jobs/pakistan/online/computer-software",
)
USER_AGENT = "CareerPath-AI/0.1"
MAX_PAGE_BYTES = 3 * 1024 * 1024
MAX_DETAILS_PER_TRACK = 12

_ROBOTS: RobotFileParser | None = None
_ROBOTS_LOCK = threading.Lock()
_REQUEST_SLOT_LOCK = threading.Lock()
_LAST_REQUEST_AT = 0.0
_MIN_REQUEST_INTERVAL_SECONDS = 0.5


class PakistanJobSourceError(RuntimeError):
    """Public Pakistan job listings could not be collected."""


class _ListingParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.jobs: list[dict[str, str]] = []
        self._anchor: dict[str, str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "a":
            return
        attributes = dict(attrs)
        href = attributes.get("href") or ""
        if re.fullmatch(r"/jobs/job/\d+/?", href):
            self._anchor = {
                "href": href,
                "title": attributes.get("title") or "",
                "text": "",
            }

    def handle_data(self, data: str) -> None:
        if self._anchor is not None:
            self._anchor["text"] += data.strip() + " "

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._anchor is not None:
            title = self._anchor["title"].strip()
            if not title:
                title = re.sub(r"\s+", " ", self._anchor["text"]).strip()
            if title and title.casefold() != "view job":
                self.jobs.append(
                    {
                        "url": urljoin(BASE_URL, self._anchor["href"]),
                        "title": title,
                    }
                )
            self._anchor = None


class _DetailParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.company_links: list[str] = []
        self.text_parts: list[str] = []
        self._skip_depth = 0
        self._heading: str | None = None
        self._heading_parts: list[str] = []
        self._inside_h1 = False
        self._started_main = False
        self._finished_main = False
        self._anchor_is_company = False
        self._company_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag in {"script", "style", "noscript", "svg"}:
            self._skip_depth += 1
            return
        if self._skip_depth:
            return
        if tag in {"p", "div", "h1", "h2", "h3", "li", "br", "section"}:
            self._append_line_break()
        if tag == "h1":
            self._inside_h1 = True
            self._started_main = True
        elif tag in {"h2", "h3"}:
            self._heading = tag
            self._heading_parts = []
        elif tag == "a":
            href = attributes.get("href") or ""
            self._anchor_is_company = "/companies/company/" in href
            self._company_text = []

    def _append_line_break(self) -> None:
        if self.text_parts and not self.text_parts[-1].endswith("\n"):
            self.text_parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth or self._finished_main:
            return
        clean = re.sub(r"\s+", " ", data).strip()
        if not clean:
            return
        if self._inside_h1:
            self.title += clean + " "
        elif self._started_main:
            self.text_parts.append(clean)
        if self._heading:
            self._heading_parts.append(clean)
        if self._anchor_is_company:
            self._company_text.append(clean)

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript", "svg"} and self._skip_depth:
            self._skip_depth -= 1
            return
        if self._skip_depth:
            return
        if tag in {"p", "div", "h1", "h2", "h3", "li", "br", "section"}:
            self._append_line_break()
        if tag == "h1":
            self._inside_h1 = False
        elif self._heading == tag:
            heading = " ".join(self._heading_parts).casefold()
            if heading.startswith(("more roles like this", "about the employer", "employee reviews")):
                self._finished_main = True
            self._heading = None
        elif tag == "a":
            if self._anchor_is_company:
                company = " ".join(self._company_text).strip()
                if company:
                    self.company_links.append(company)
            self._anchor_is_company = False
            self._company_text = []


def _robots_parser() -> RobotFileParser:
    global _ROBOTS
    with _ROBOTS_LOCK:
        if _ROBOTS is not None:
            return _ROBOTS
        _wait_for_request_slot()
        request = Request(f"{BASE_URL}/robots.txt", headers={"User-Agent": USER_AGENT})
        try:
            with urlopen(request, timeout=8) as response:
                text = response.read(256 * 1024).decode("utf-8", "replace")
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            raise PakistanJobSourceError(
                "Could not read Mustakbil robots.txt; refusing to scrape without its rules."
            ) from exc
        parser = RobotFileParser()
        parser.set_url(f"{BASE_URL}/robots.txt")
        parser.parse(text.splitlines())
        _ROBOTS = parser
        return parser


def _allowed_url(url: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in {
        "www.mustakbil.com",
        "mustakbil.com",
    }:
        return False
    return _robots_parser().can_fetch(USER_AGENT, url)


def _wait_for_request_slot() -> None:
    global _LAST_REQUEST_AT
    with _REQUEST_SLOT_LOCK:
        wait_seconds = _MIN_REQUEST_INTERVAL_SECONDS - (
            time.monotonic() - _LAST_REQUEST_AT
        )
        if wait_seconds > 0:
            time.sleep(wait_seconds)
        _LAST_REQUEST_AT = time.monotonic()


def _fetch_html(url: str) -> str:
    if not _allowed_url(url):
        raise PakistanJobSourceError("The requested Mustakbil path is not allowed by robots.txt.")
    _wait_for_request_slot()
    request = Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urlopen(request, timeout=10) as response:
            payload = response.read(MAX_PAGE_BYTES + 1)
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        raise PakistanJobSourceError("Mustakbil did not return the requested public page.") from exc
    if len(payload) > MAX_PAGE_BYTES:
        raise PakistanJobSourceError("Mustakbil page exceeded the configured size limit.")
    return payload.decode("utf-8", "replace")


def _is_relevant_title(title: str, career_track: str) -> bool:
    value = title.casefold()
    if career_track == "web_development":
        return bool(
            re.search(
                r"\b(web|frontend|front[- ]end|backend|back[- ]end|full[- ]stack|software (?:developer|engineer)|developer|react|javascript|wordpress)\b",
                value,
            )
        )
    return bool(
        re.search(
            r"\b(machine learning|ml engineer|artificial intelligence|ai engineer|ai|data scientist|data science|deep learning|computer vision|nlp|llm|python)\b",
            value,
        )
    )


def _posted_at(text: str) -> datetime | None:
    match = re.search(
        r"\bPosted\b[^.\n]{0,80}?\bon\s+(\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4})",
        text,
        re.IGNORECASE,
    )
    if not match:
        return None
    for date_format in ("%d %b %Y", "%d %B %Y"):
        try:
            return datetime.strptime(match.group(1), date_format).replace(tzinfo=UTC)
        except ValueError:
            continue
    return None


def _location(text: str) -> str:
    for label in ("Fully remote", "Remote", "Karachi", "Lahore", "Islamabad", "Rawalpindi", "Peshawar", "Faisalabad", "Quetta"):
        if re.search(rf"\b{re.escape(label)}\b", text, re.IGNORECASE):
            return f"{label}, Pakistan"
    if re.search(r"\bPakistan\b", text, re.IGNORECASE):
        return "Pakistan"
    return "Not specified"


def _experience_level(title: str, text: str) -> str:
    value = f"{title} {text[:3000]}".casefold()
    if re.search(r"\b(intern|graduate|entry[- ]level|junior|fresh graduate)\b", value):
        return "entry"
    if re.search(r"\b(senior|staff|principal|lead)\b", title.casefold()):
        return "senior"
    years = re.search(r"\b(?:at least\s+)?(\d+)\+?\s+years?\b", value)
    if years:
        years_required = int(years.group(1))
        if years_required <= 1:
            return "entry"
        if years_required >= 5:
            return "senior"
        return "intermediate"
    return "unspecified"


def scrape_pakistan_jobs(career_track: str, extra_urls: list[str] | None = None) -> tuple[list[dict], int]:
    """Scrape current, public job detail pages while honoring site crawl rules."""
    listings: dict[str, str] = {}
    for path in LISTING_PATHS:
        page = _fetch_html(urljoin(BASE_URL, path))
        parser = _ListingParser()
        parser.feed(page)
        for job in parser.jobs:
            listings.setdefault(job["url"], job["title"])

    for url in extra_urls or []:
        parsed = urlparse(url)
        if (
            parsed.hostname in {"www.mustakbil.com", "mustakbil.com"}
            and re.fullmatch(r"/jobs/job/\d+/?", parsed.path)
        ):
            listings.setdefault(url, "")

    candidates = [
        (url, title)
        for url, title in listings.items()
        if not title or _is_relevant_title(title, career_track)
    ][:MAX_DETAILS_PER_TRACK]

    jobs: list[dict] = []
    duplicate_count = 0
    seen_fingerprints: set[tuple[str, str]] = set()
    with ThreadPoolExecutor(max_workers=3) as executor:
        futures = {
            executor.submit(_fetch_html, url): (url, listing_title)
            for url, listing_title in candidates
        }
        for future in as_completed(futures):
            url, listing_title = futures[future]
            try:
                page = future.result()
            except PakistanJobSourceError:
                continue
            parser = _DetailParser()
            parser.feed(page)
            title = re.sub(r"\s+", " ", parser.title).strip() or listing_title
            description = "".join(parser.text_parts)
            description = re.sub(r"[ \t]+", " ", description)
            description = re.sub(r" *\n *", "\n", description).strip()
            if not title or not description:
                continue
            fingerprint = (title.casefold(), url.rstrip("/").casefold())
            if fingerprint in seen_fingerprints:
                duplicate_count += 1
                continue
            seen_fingerprints.add(fingerprint)
            company = parser.company_links[0] if parser.company_links else "Not specified"
            posted_at = _posted_at(description)
            jobs.append(
                {
                    "title": title,
                    "company_name": company,
                    "location": _location(description),
                    "description": description,
                    "url": url,
                    "created_at": posted_at.timestamp() if posted_at else None,
                    "tags": [],
                }
            )

    if not jobs:
        raise PakistanJobSourceError(
            "Mustakbil returned no readable, relevant Pakistan job details for this track."
        )
    return jobs, duplicate_count
