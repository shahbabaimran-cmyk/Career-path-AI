"""Collect a bounded sample of live job evidence and cross-check technologies."""

from __future__ import annotations

import html
import os
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from app.agent_schemas import (
    CareerTrack,
    EvidenceCategory,
    EvidenceRecord,
    JobPostingRecord,
    MarketProfile,
    MarketSkillRecord,
    Reliability,
    TechnologyStatus,
)
from services.market.pakistan_jobs import PakistanJobSourceError, scrape_pakistan_jobs
from services.market.web_search import search_pakistan_job_urls
from services.market.youtube import search_latest_videos
from services.market.apish_jobs import search_pakistan_job_results as search_apish_job_results
from services.market.apify_jobs import search_pakistan_job_results as search_apify_job_results
from services.market.langsearch import search_pakistan_job_results as search_langsearch_job_results
from services.market.youtube_transcripts import enrich_video_transcripts


JOB_SOURCE_NAME = "Mustakbil.com Pakistan public job listings"
MAX_JOBS = 300
MAX_EVIDENCE_PER_SKILL = 3

SKILLS: dict[CareerTrack, tuple[dict, ...]] = {
    CareerTrack.WEB_DEVELOPMENT: (
        {"id": "html-css", "name": "HTML/CSS", "terms": ("html", "css")},
        {"id": "javascript", "name": "JavaScript", "terms": ("javascript", "js")},
        {"id": "typescript", "name": "TypeScript", "terms": ("typescript",)},
        {"id": "react", "name": "React", "terms": ("react",)},
        {"id": "nodejs", "name": "Node.js", "terms": ("node.js", "nodejs")},
        {"id": "rest-apis", "name": "REST APIs", "terms": ("rest api", "restful api")},
        {"id": "sql", "name": "SQL", "terms": ("sql", "postgresql", "mysql")},
        {"id": "git", "name": "Git", "terms": ("git", "github")},
        {"id": "testing", "name": "Testing", "terms": ("unit testing", "jest", "playwright")},
        {"id": "docker", "name": "Docker", "terms": ("docker",)},
    ),
    CareerTrack.ML_AI_ENGINEERING: (
        {"id": "python", "name": "Python", "terms": ("python",)},
        {"id": "sql", "name": "SQL", "terms": ("sql", "postgresql", "mysql")},
        {"id": "numpy", "name": "NumPy", "terms": ("numpy",)},
        {"id": "pandas", "name": "Pandas", "terms": ("pandas",)},
        {"id": "scikit-learn", "name": "scikit-learn", "terms": ("scikit-learn", "scikit learn")},
        {"id": "pytorch", "name": "PyTorch", "terms": ("pytorch", "torch")},
        {"id": "tensorflow", "name": "TensorFlow", "terms": ("tensorflow", "keras")},
        {"id": "llm-rag", "name": "LLMs and RAG", "terms": ("llm", "large language model", "rag", "retrieval augmented generation")},
        {"id": "rest-apis", "name": "REST APIs", "terms": ("rest api", "restful api")},
        {"id": "docker", "name": "Docker", "terms": ("docker",)},
    ),
}

class MarketSourceError(RuntimeError):
    """A required job-market source could not be collected."""


def _plain_text(value: object) -> str:
    text = html.unescape(str(value or ""))
    text = re.sub(r"<[^>]*>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _parse_datetime(value: object) -> datetime | None:
    if value is None or value == "":
        return None
    try:
        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(value, tz=UTC)
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed
    except (ValueError, OverflowError, OSError):
        return None


def _positive_env_int(name: str, default: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError as exc:
        raise MarketSourceError(f"{name} must be a positive integer.") from exc
    if value <= 0:
        raise MarketSourceError(f"{name} must be a positive integer.")
    return value


def _skill_matches(text: str, skill: dict) -> bool:
    if skill["id"] == "react":
        return bool(
            re.search(
                r"(?<!\w)(?:React(?:\.js)?|reactjs)(?!\w)",
                text,
            )
        )
    folded = text.casefold()
    return any(
        re.search(r"(?<!\w)" + re.escape(term.casefold()) + r"(?!\w)", folded)
        for term in skill["terms"]
    )


def _experience_level(title: str) -> str:
    value = title.casefold()
    if re.search(r"\b(intern|graduate|entry[- ]level|junior|jr\.?)\b", value):
        return "entry"
    if re.search(r"\b(senior|staff|principal|lead|director|head)\b", value):
        return "senior"
    if re.search(r"\b(mid[- ]level|intermediate)\b", value):
        return "intermediate"
    return "unspecified"


def _is_relevant(title: str, track: CareerTrack, matches: list[dict]) -> bool:
    title_text = title.casefold()
    if track == CareerTrack.WEB_DEVELOPMENT:
        web_specific_title = bool(
            re.search(
                r"\b(front[- ]?end|back[- ]?end|full[- ]stack|web developer|web engineer)\b",
                title_text,
            )
        )
        unrelated_specialty = bool(
            re.search(
                r"\b(machine learning|ml engineer|artificial intelligence|ai model|ai engineer|data scientist|data science|generative ai|llm)\b",
                title_text,
            )
        )
        software_title = bool(
            re.search(r"\bsoftware (?:developer|engineer)\b", title_text)
        )
        title_match = web_specific_title or (
            software_title and not unrelated_specialty
        )
        if unrelated_specialty and not web_specific_title:
            return False
    else:
        title_match = bool(
            re.search(
                r"\b(machine learning|ml engineer|ai engineer|artificial intelligence|llm engineer|generative ai|applied scientist|data scientist)\b",
                title_text,
            )
        )
    technical_title = bool(
        re.search(r"\b(developer|engineer|programmer|scientist|researcher)\b", title_text)
    )
    return title_match or (technical_title and len(matches) >= 2)


def _classify_mention(text: str, skill: dict) -> str:
    folded = text.casefold()
    for term in skill["terms"]:
        match = re.search(
            r"(?<!\w)" + re.escape(term.casefold()) + r"(?!\w)",
            folded,
        )
        if not match:
            continue
        boundaries = ".!?;\n"
        sentence_start = max(
            (folded.rfind(boundary, 0, match.start()) for boundary in boundaries),
            default=-1,
        ) + 1
        following = [
            folded.find(boundary, match.end())
            for boundary in boundaries
            if folded.find(boundary, match.end()) >= 0
        ]
        sentence_end = min(following) if following else len(folded)
        sentence = folded[sentence_start:sentence_end]
        if re.search(r"\b(preferred|nice to have|bonus|a plus|desirable)\b", sentence):
            return "preferred"
        if re.search(r"\b(not required|optional|not essential)\b", sentence):
            return "unspecified"
        if re.search(r"\b(required|must have|requirements|proficient in|experience with)\b", sentence):
            return "required"
    return "unspecified"


_REQUIREMENT_SECTION_START = re.compile(
    r"\b(?:required\s*:|required\s+qualifications?|requirements?(?:\s+and\s+qualifications?)?|"
    r"qualifications?|skills?\s+required|required\s+skills?|technical\s+requirements?|"
    r"what\s+you\s+(?:need|'ll\s+need)|what\s+we\s+(?:are|'re)\s+looking\s+for)\b\s*:?\s*",
    re.IGNORECASE,
)
_REQUIREMENT_SECTION_END = re.compile(
    r"\b(?:preferred(?:\s+(?:qualifications?|skills?))?|nice\s+to\s+have|"
    r"responsibilities|key\s+responsibilities|what\s+you\s+(?:will|'ll)\s+be\s+doing|"
    r"about\s+(?:us|the\s+role|the\s+company|the\s+employer)|benefits|"
    r"what\s+we\s+offer|application\s+process|how\s+to\s+apply|apply(?:\s+now|\s+online)?|process|"
    r"company\s+overview)\b\s*:?\s*",
    re.IGNORECASE,
)
_REQUIREMENT_SENTENCE = re.compile(
    r"\b(?:required|must\s+have|experience\s+with|proficient\s+in|qualifications?|"
    r"strong\s+(?:skills?|knowledge)|knowledge\s+of|familiarity\s+with|degree\s+in)\b",
    re.IGNORECASE,
)


def _extract_requirements_text(text: str) -> str:
    """Keep only explicit requirement sections or sentences from a job ad."""
    normalized = _plain_text(text).replace("’", "'")
    starts = list(_REQUIREMENT_SECTION_START.finditer(normalized))
    sections: list[str] = []
    for index, start in enumerate(starts):
        next_start = starts[index + 1].start() if index + 1 < len(starts) else len(normalized)
        end = next(
            (
                marker.start()
                for marker in _REQUIREMENT_SECTION_END.finditer(normalized, start.end())
                if marker.start() < next_start
            ),
            next_start,
        )
        section = normalized[start.end():end].strip(" :-")
        if re.search(r"[A-Za-z0-9]", section):
            sections.append(section)

    if not sections:
        sections = [
            sentence.strip()
            for sentence in re.split(r"(?<=[.!?])\s+|[•\n]+", normalized)
            if (
                sentence.strip()
                and re.search(
                    r"[A-Za-z0-9]",
                    _REQUIREMENT_SECTION_START.sub("", sentence).strip(" :-"),
                )
                and _REQUIREMENT_SENTENCE.search(sentence)
            )
        ]
    return "\n".join(dict.fromkeys(sections))[:2000]


def _skill_context(text: str, skill: dict) -> str:
    folded = text.casefold()
    patterns = (
        (r"(?<!\w)(?:react(?:\.js)?|reactjs)(?!\w)",)
        if skill["id"] == "react"
        else tuple(r"(?<!\w)" + re.escape(term.casefold()) + r"(?!\w)" for term in skill["terms"])
    )
    for pattern in patterns:
        match = re.search(pattern, folded)
        if not match:
            continue
        boundaries = ".!?;\n"
        sentence_start = max(
            (folded.rfind(boundary, 0, match.start()) for boundary in boundaries),
            default=-1,
        ) + 1
        following = [
            folded.find(boundary, match.end())
            for boundary in boundaries
            if folded.find(boundary, match.end()) >= 0
        ]
        sentence_end = min(following) if following else len(text)
        context = re.sub(r"\s+", " ", text[sentence_start:sentence_end]).strip()
        if context:
            return context[:320]
    return f"Posting mentioned {skill['name']}."


def _classify_job_skill(
    description: str,
    requirements_text: str,
    skill: dict,
) -> str:
    if requirements_text and _skill_matches(requirements_text, skill):
        context = _skill_context(requirements_text, skill)
        if re.search(r"\b(not required|optional|not essential)\b", context, re.I):
            return "unspecified"
        classification = _classify_mention(requirements_text, skill)
        return "preferred" if classification == "preferred" else "required"
    return _classify_mention(description, skill)


def _external_job_candidates(
    results: list[dict[str, str | None]],
    track: CareerTrack,
    provider: str,
) -> list[dict]:
    candidates: list[dict] = []
    taxonomy = SKILLS[track]
    job_language = re.compile(
        r"\b(requirements?|qualifications?|responsibilities|apply|hiring|"
        r"vacancy|salary|experience|job opening)\b",
        re.IGNORECASE,
    )
    for result in results:
        title = _plain_text(result.get("title"))
        description = _plain_text(result.get("text"))
        source_url = _plain_text(result.get("url"))
        if not title or not description or not source_url.startswith("https://"):
            continue
        matched = [skill for skill in taxonomy if _skill_matches(
            f"{title} {description}", skill
        )]
        if not _is_relevant(title, track, matched) or not job_language.search(
            f"{title} {description} {source_url}"
        ):
            continue

        title_company = re.search(r"\bat\s+([^|,;]+)", title, re.IGNORECASE)
        company = _plain_text(title_company.group(1)) if title_company else "Not specified"
        posted_at = _parse_datetime(result.get("published_at"))
        candidates.append(
            {
                "title": title,
                "company": company,
                "location": "Pakistan (search-targeted)",
                "experience_level": _experience_level(title),
                "description": description,
                "posted_at": posted_at,
                "source_url": source_url,
                "matched": matched,
                "source_provider": provider,
                "reliability": Reliability.UNASSESSED,
            }
        )
    return candidates


def _bayt_job_candidates(
    results: list[dict[str, object]],
    track: CareerTrack,
) -> list[dict]:
    candidates: list[dict] = []
    taxonomy = SKILLS[track]
    for result in results:
        if result.get("expired") is True:
            continue
        title = _plain_text(result.get("title"))
        description = _plain_text(result.get("text"))
        source_url = _plain_text(result.get("url"))
        if not title or not description or not source_url.startswith("https://"):
            continue

        matched = [
            skill
            for skill in taxonomy
            if _skill_matches(f"{title} {description}", skill)
        ]
        if not _is_relevant(title, track, matched):
            continue
        candidates.append(
            {
                "title": title,
                "company": _plain_text(result.get("company")) or "Not specified",
                "location": _plain_text(result.get("location")) or "Pakistan",
                "experience_level": _experience_level(title),
                "description": description,
                "posted_at": _parse_datetime(result.get("published_at")),
                "source_url": source_url,
                "matched": matched,
                "source_provider": "Bayt via API.SH",
                "reliability": (
                    Reliability.PRIMARY
                    if result.get("detailed") is True
                    else Reliability.UNASSESSED
                ),
            }
        )
    return candidates


def _market_jobs(
    track: CareerTrack,
) -> tuple[list[dict], int, str]:
    with ThreadPoolExecutor(max_workers=4) as pool:
        rapid_future = pool.submit(search_pakistan_job_urls, track)
        apify_future = pool.submit(search_apify_job_results, track)
        langsearch_future = pool.submit(search_langsearch_job_results, track)
        apish_future = pool.submit(search_apish_job_results, track)
        search_urls, rapid_status = rapid_future.result()
        apify_results, apify_status = apify_future.result()
        langsearch_results, langsearch_status = langsearch_future.result()
        apish_results, apish_status = apish_future.result()
    try:
        raw_jobs, duplicate_count = scrape_pakistan_jobs(
            track.value,
            extra_urls=search_urls,
        )
    except PakistanJobSourceError as exc:
        raise MarketSourceError(str(exc)) from exc

    max_age_days = _positive_env_int("MARKET_MAX_JOB_AGE_DAYS", 180)
    cutoff = datetime.now(UTC) - timedelta(days=max_age_days)
    taxonomy = SKILLS[track]
    relevant = [
        *_external_job_candidates(apify_results, track, "Apify Google Search"),
        *_external_job_candidates(langsearch_results, track, "LangSearch"),
        *_bayt_job_candidates(apish_results, track),
    ]
    seen_urls: set[str] = set()
    seen_fingerprints: set[tuple[str, str, str]] = set()
    seen_duplicate_count = duplicate_count

    all_raw_jobs = [
        *raw_jobs[:MAX_JOBS],
        *[
            {
                "title": job["title"],
                "company_name": job["company"],
                "location": job["location"],
                "description": job["description"],
                "url": job["source_url"],
                "created_at": job["posted_at"],
                "tags": [],
                "_provider": job["source_provider"],
                "_reliability": job["reliability"],
            }
            for job in relevant
        ],
    ]
    relevant = []
    for raw in all_raw_jobs:
        if not isinstance(raw, dict):
            continue
        if raw.get("active") is False:
            continue
        expires_at = _parse_datetime(raw.get("expires_at"))
        posted_at = _parse_datetime(raw.get("created_at"))
        if expires_at and expires_at <= datetime.now(UTC):
            continue
        if posted_at and posted_at < cutoff:
            continue

        title = _plain_text(raw.get("title"))
        company = _plain_text(raw.get("company_name"))
        location = _plain_text(raw.get("location")) or "Not specified"
        source_url = _plain_text(raw.get("url"))
        if not title or not company or not source_url.startswith("https://"):
            continue

        description = _plain_text(raw.get("description"))
        tags = raw.get("tags") if isinstance(raw.get("tags"), list) else []
        combined = " ".join((title, description, " ".join(map(str, tags))))
        matched = [skill for skill in taxonomy if _skill_matches(combined, skill)]
        if not _is_relevant(title, track, matched):
            continue
        requirements_text = _extract_requirements_text(description)
        required_skills = [
            skill
            for skill in matched
            if _classify_job_skill(description, requirements_text, skill) == "required"
        ]
        preferred_skills = [
            skill
            for skill in matched
            if _classify_job_skill(description, requirements_text, skill) == "preferred"
        ]

        dedupe_key = source_url.rstrip("/").casefold()
        fingerprint = (company.casefold(), title.casefold(), location.casefold())
        has_company = company.casefold() != "not specified"
        if dedupe_key in seen_urls or (
            has_company and fingerprint in seen_fingerprints
        ):
            seen_duplicate_count += 1
            continue
        seen_urls.add(dedupe_key)
        if has_company:
            seen_fingerprints.add(fingerprint)

        relevant.append(
            {
                "title": title,
                "company": company,
                "location": location,
                "experience_level": _experience_level(title),
                "description": description,
                "requirements_text": requirements_text,
                "posted_at": posted_at,
                "source_url": source_url,
                "matched": matched,
                "required_skills": required_skills,
                "preferred_skills": preferred_skills,
                "source_provider": raw.get("_provider", "Mustakbil.com"),
                "reliability": raw.get("_reliability", Reliability.PRIMARY),
            }
        )

    status = "; ".join(
        (rapid_status, apify_status, langsearch_status, apish_status)
    )
    return relevant, seen_duplicate_count, status


def _confidence(posting_count: int, company_count: int) -> str:
    if posting_count >= 10 and company_count >= 5:
        return "medium"
    if posting_count >= 3 and company_count >= 3:
        return "low"
    return "very_low"


def collect_market_profile(track: CareerTrack) -> MarketProfile:
    """Extract role requirements and transcript topics from Pakistan job listings."""
    with ThreadPoolExecutor(max_workers=2) as source_pool:
        jobs_future = source_pool.submit(_market_jobs, track)
        youtube_future = source_pool.submit(search_latest_videos, track)
        jobs, duplicate_count, search_status = jobs_future.result()
        videos, youtube_status = youtube_future.result()

    collected_at = datetime.now(UTC)
    taxonomy = SKILLS[track]
    videos, transcript_topics, transcript_status = enrich_video_transcripts(
        videos,
        taxonomy,
        track=track,
    )
    profile_skills: list[MarketSkillRecord] = []

    for skill in taxonomy:
        matching_jobs = [job for job in jobs if skill in job["matched"]]
        required_jobs = [
            job for job in matching_jobs if skill in job["required_skills"]
        ]
        preferred_jobs = [
            job for job in matching_jobs if skill in job["preferred_skills"]
        ]
        companies = {
            job["company"].casefold()
            for job in matching_jobs
            if job["company"].casefold() != "not specified"
        }
        posting_evidence = [
            EvidenceRecord(
                title=f"{job['title']} at {job['company']}",
                url=job["source_url"],
                category=EvidenceCategory.JOB_POSTING,
                publication_date=job["posted_at"],
                retrieved_at=collected_at,
                extracted_information=_skill_context(
                    job["requirements_text"] or job["description"],
                    skill,
                ),
                associated_skills=[skill["name"]],
                reliability=job["reliability"],
            )
            for job in required_jobs[:MAX_EVIDENCE_PER_SKILL]
        ]
        video_evidence = [
            EvidenceRecord(
                title=f"{video.title} transcript topic",
                url=video.url,
                category=EvidenceCategory.YOUTUBE_TRANSCRIPT,
                retrieved_at=collected_at,
                extracted_information=(
                    "Authorized transcript learning module covers: "
                    + ", ".join(video.transcript_topics_by_skill[skill["id"]])
                ),
                associated_skills=[skill["name"]],
                reliability=Reliability.UNASSESSED,
            )
            for video in videos
            if skill["id"] in video.transcript_topics_by_skill
        ][:MAX_EVIDENCE_PER_SKILL]
        levels = sorted(
            {job["experience_level"] for job in matching_jobs if job["experience_level"] != "unspecified"}
        )
        count = len(matching_jobs)
        profile_skills.append(
            MarketSkillRecord(
                skill_id=skill["id"],
                name=skill["name"],
                relevant_postings=len(jobs),
                postings_mentioning=count,
                demand_frequency_percent=(
                    round(count / len(jobs) * 100, 1) if jobs else 0
                ),
                independent_companies=len(companies),
                required_mentions=len(required_jobs),
                preferred_mentions=len(preferred_jobs),
                experience_levels=levels,
                technology_status=TechnologyStatus.UNVERIFIED,
                verification="unverified",
                confidence=_confidence(count, len(companies)),
                evidence=[*posting_evidence, *video_evidence],
                learning_topics=transcript_topics.get(skill["id"], []),
            )
        )

    profile_skills.sort(
        key=lambda skill: (
            -skill.required_mentions,
            skill.name.casefold(),
        )
    )
    postings = [
        JobPostingRecord(
            title=job["title"],
            company=job["company"],
            location=job["location"],
            experience_level=job["experience_level"],
            required_skills=[skill["name"] for skill in job["required_skills"]],
            preferred_skills=[skill["name"] for skill in job["preferred_skills"]],
            unspecified_skills=[
                skill["name"]
                for skill in job["matched"]
                if skill not in job["required_skills"]
                and skill not in job["preferred_skills"]
            ],
            requirements_text=job["requirements_text"],
            source_provider=job["source_provider"],
            posted_at=job["posted_at"],
            source_url=job["source_url"],
        )
        for job in jobs[:20]
    ]
    max_fresh_days = _positive_env_int("MARKET_FRESH_DAYS", 14)
    max_age_days = _positive_env_int("MARKET_MAX_JOB_AGE_DAYS", 180)

    source_providers = {job["source_provider"] for job in jobs}
    source_name = (
        JOB_SOURCE_NAME
        if source_providers <= {"Mustakbil.com"}
        else ", ".join(sorted(source_providers))
    )
    return MarketProfile(
        snapshot_id=str(uuid4()),
        career_track=track,
        collected_at=collected_at,
        last_successful_collection_at=collected_at,
        source_name=source_name,
        web_search_status=search_status,
        youtube_status=youtube_status,
        transcript_status=transcript_status,
        youtube_videos=videos,
        scheduled_refresh_interval_hours=_positive_env_int(
            "MARKET_REFRESH_INTERVAL_HOURS",
            24,
        ),
        dataset_size=len(jobs),
        duplicate_postings_removed=duplicate_count,
        freshness_status=(
            f"collected now; postings capped at {max_age_days} days old; "
            f"evidence freshness window {max_fresh_days} days"
        ),
        skills=profile_skills,
        sample_postings=postings,
        limitations=[
            "This is a bounded sample of public Pakistan listings, not the whole national job market.",
            "The roadmap includes only skills extracted as required in sampled postings.",
            "YouTube transcript topics are learning guidance and do not count as job requirements.",
            "YouTube captions require OAuth authorization to edit the video's caption track.",
        ],
    )
