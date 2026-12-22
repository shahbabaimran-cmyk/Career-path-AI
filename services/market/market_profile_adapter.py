"""Adapt the auditable market dataset to the existing roadmap profile contract."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime
from typing import Any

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


_ROADMAP_SKILL_MAPPINGS: dict[CareerTrack, tuple[dict[str, Any], ...]] = {
    CareerTrack.WEB_DEVELOPMENT: (
        {"id": "html-css", "name": "HTML/CSS", "source_ids": ("html", "css"), "mode": "all"},
        {"id": "javascript", "name": "JavaScript", "source_ids": ("javascript",)},
        {"id": "typescript", "name": "TypeScript", "source_ids": ("typescript",)},
        {"id": "react", "name": "React", "source_ids": ("react",)},
        {"id": "nodejs", "name": "Node.js", "source_ids": ("nodejs",)},
        {"id": "rest-apis", "name": "REST APIs", "source_ids": ("rest-apis",)},
        {"id": "sql", "name": "SQL", "source_ids": ("sql", "postgresql", "mysql")},
        {"id": "git", "name": "Git", "source_ids": ("git",)},
        {"id": "testing", "name": "Testing", "source_ids": ("playwright", "jest")},
        {"id": "docker", "name": "Docker", "source_ids": ("docker",)},
    ),
    CareerTrack.ML_AI_ENGINEERING: (
        {"id": "python", "name": "Python", "source_ids": ("python",)},
        {"id": "sql", "name": "SQL", "source_ids": ("sql", "postgresql", "mysql")},
        {"id": "numpy", "name": "NumPy", "source_ids": ("numpy",)},
        {"id": "pandas", "name": "Pandas", "source_ids": ("pandas",)},
        {"id": "scikit-learn", "name": "scikit-learn", "source_ids": ("scikit-learn",)},
        {"id": "pytorch", "name": "PyTorch", "source_ids": ("pytorch",)},
        {"id": "tensorflow", "name": "TensorFlow", "source_ids": ("tensorflow",)},
        {
            "id": "llm-rag",
            "name": "LLMs and RAG",
            "source_ids": ("llms", "rag"),
            "mode": "all",
        },
        {"id": "rest-apis", "name": "REST APIs", "source_ids": ("rest-apis",)},
        {"id": "docker", "name": "Docker", "source_ids": ("docker",)},
    ),
}


class MarketProfileAdapterError(RuntimeError):
    """A collected dataset could not be represented as a roadmap market profile."""


def _parse_datetime(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        try:
            parsed_date = date.fromisoformat(value)
        except ValueError:
            return None
        return datetime.combine(parsed_date, datetime.min.time(), UTC)
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed


def _experience_level(title: str) -> str:
    value = title.casefold()
    if re.search(r"\b(intern|graduate|entry[- ]level|junior|jr\.?)\b", value):
        return "entry"
    if re.search(r"\b(senior|staff|principal|lead|director|head)\b", value):
        return "senior"
    if re.search(r"\b(mid[- ]level|intermediate)\b", value):
        return "intermediate"
    return "unspecified"


def _mentions_for_mapping(
    job: dict[str, Any],
    mapping: dict[str, Any],
) -> list[dict[str, Any]]:
    mentions_by_id: dict[str, list[dict[str, Any]]] = {}
    for evidence in job.get("skills", []):
        if isinstance(evidence, dict):
            mentions_by_id.setdefault(evidence.get("skill_id", ""), []).append(evidence)

    source_ids = mapping["source_ids"]
    if mapping.get("mode") == "all":
        if not all(mentions_by_id.get(skill_id) for skill_id in source_ids):
            return []
        shared_types = set.intersection(
            *(
                {
                    item.get("requirement_type")
                    for item in mentions_by_id[skill_id]
                }
                for skill_id in source_ids
            )
        )
        return [
            item
            for skill_id in source_ids
            for item in mentions_by_id[skill_id]
            if item.get("requirement_type") in shared_types
        ]
    return [
        item
        for skill_id in source_ids
        for item in mentions_by_id.get(skill_id, [])
    ]


def market_profile_from_dataset(
    snapshot: dict[str, Any],
    track: CareerTrack,
    existing_profile: MarketProfile | None = None,
) -> MarketProfile:
    """Build a roadmap-compatible profile without weakening job evidence rules."""
    try:
        collected_at = _parse_datetime(snapshot["collected_at"])
        if collected_at is None:
            raise ValueError("invalid collection timestamp")
        jobs = [
            job
            for job in snapshot["jobs"]
            if job.get("career_track") == track.value
            and job.get("date_status") == "within_window"
        ]
        demand_records = {
            item["id"]: item
            for item in snapshot["skills_by_track"][track.value]
        }
        report = snapshot["report"]
    except (KeyError, TypeError, ValueError) as exc:
        raise MarketProfileAdapterError(
            "The persisted job-market snapshot is missing required profile data."
        ) from exc

    previous_skills = (
        {skill.skill_id: skill for skill in existing_profile.skills}
        if existing_profile and existing_profile.career_track == track
        else {}
    )
    mapped_skills: list[MarketSkillRecord] = []
    for mapping in _ROADMAP_SKILL_MAPPINGS[track]:
        skill_mentions: list[tuple[dict[str, Any], list[dict[str, Any]]]] = []
        for job in jobs:
            mentions = _mentions_for_mapping(job, mapping)
            if mentions:
                skill_mentions.append((job, mentions))
        if not skill_mentions:
            continue

        required_count = sum(
            any(item.get("requirement_type") == "mandatory" for item in mentions)
            for _, mentions in skill_mentions
        )
        preferred_count = sum(
            any(item.get("requirement_type") == "preferred" for item in mentions)
            for _, mentions in skill_mentions
        )
        alternative_count = sum(
            any(item.get("requirement_type") == "alternative" for item in mentions)
            for _, mentions in skill_mentions
        )
        companies = {
            str(job.get("company", "")).casefold()
            for job, _ in skill_mentions
            if job.get("company")
        }
        record = demand_records
        verification_statuses = {
            record[skill_id]["verification"]["verification_status"]
            for skill_id in mapping["source_ids"]
            if skill_id in record and isinstance(record[skill_id].get("verification"), dict)
        }
        verification = (
            next(iter(verification_statuses))
            if len(verification_statuses) == 1
            else "unverified"
        )
        evidence_records: list[EvidenceRecord] = []
        for job, mentions in skill_mentions[:3]:
            quote = "\n".join(dict.fromkeys(
                str(item.get("evidence", "")).strip()
                for item in mentions
                if item.get("evidence")
            ))
            if not quote:
                continue
            evidence_records.append(
                EvidenceRecord(
                    title=f"{job.get('job_title', 'Job posting')} at {job.get('company', 'Not specified')}",
                    url=job["source_url"],
                    category=EvidenceCategory.JOB_POSTING,
                    publication_date=_parse_datetime(job.get("posting_date")),
                    retrieved_at=collected_at,
                    extracted_information=quote,
                    associated_skills=[mapping["name"]],
                    reliability=Reliability.PRIMARY,
                )
            )
        prior_skill = previous_skills.get(mapping["id"])
        mapped_skills.append(
            MarketSkillRecord(
                skill_id=mapping["id"],
                name=mapping["name"],
                relevant_postings=len(jobs),
                postings_mentioning=len(skill_mentions),
                demand_frequency_percent=(
                    round(len(skill_mentions) / len(jobs) * 100, 2)
                    if jobs
                    else 0.0
                ),
                independent_companies=len(companies),
                required_mentions=required_count,
                preferred_mentions=preferred_count,
                alternative_mentions=alternative_count,
                experience_levels=sorted({
                    _experience_level(str(job.get("job_title", "")))
                    for job, _ in skill_mentions
                    if _experience_level(str(job.get("job_title", ""))) != "unspecified"
                }),
                technology_status=TechnologyStatus.UNVERIFIED,
                verification=verification,
                confidence=(
                    "medium"
                    if len(skill_mentions) >= 10 and len(companies) >= 5
                    else "low"
                    if len(skill_mentions) >= 3 and len(companies) >= 3
                    else "very_low"
                ),
                evidence=evidence_records,
                learning_topics=prior_skill.learning_topics if prior_skill else [],
            )
        )

    postings = []
    for job in jobs[:20]:
        required_skills = []
        preferred_skills = []
        alternative_skills = []
        for evidence in job.get("skills", []):
            name = evidence.get("skill_name")
            if not name:
                continue
            target = (
                required_skills
                if evidence.get("requirement_type") == "mandatory"
                else preferred_skills
                if evidence.get("requirement_type") == "preferred"
                else alternative_skills
                if evidence.get("requirement_type") == "alternative"
                else None
            )
            if target is not None and name not in target:
                target.append(name)
        evidence_text = "\n".join(dict.fromkeys(
            item["evidence"]
            for item in job.get("skills", [])
            if item.get("evidence")
        ))
        postings.append(
            JobPostingRecord(
                title=job["job_title"],
                company=job.get("company") or "Not specified",
                location=job.get("location") or "Not specified",
                experience_level=_experience_level(job["job_title"]),
                required_skills=required_skills,
                preferred_skills=preferred_skills,
                alternative_skills=alternative_skills,
                requirements_text=evidence_text,
                source_provider=job["source"],
                posted_at=_parse_datetime(job.get("posting_date")),
                source_url=job["source_url"],
            )
        )

    duplicate_reasons = {"duplicate_source_url", "duplicate_company_title_location"}
    duplicate_count = sum(
        count
        for reason, count in report.get("exclusions_by_reason", {}).items()
        if reason in duplicate_reasons
    )
    existing_profile = (
        existing_profile
        if existing_profile and existing_profile.career_track == track
        else None
    )
    source_names = sorted({str(job.get("source", "")) for job in jobs if job.get("source")})
    return MarketProfile(
        snapshot_id=snapshot["snapshot_id"],
        career_track=track,
        collected_at=collected_at,
        last_successful_collection_at=collected_at,
        source_name=", ".join(source_names) or "No recent relevant postings",
        web_search_status=report.get("verification_api", "not configured"),
        youtube_status=existing_profile.youtube_status if existing_profile else "not refreshed by job dataset pipeline",
        transcript_status=existing_profile.transcript_status if existing_profile else "not refreshed by job dataset pipeline",
        youtube_videos=existing_profile.youtube_videos if existing_profile else [],
        scheduled_refresh_interval_hours=(
            existing_profile.scheduled_refresh_interval_hours
            if existing_profile
            else 24
        ),
        dataset_size=len(jobs),
        duplicate_postings_removed=duplicate_count,
        freshness_status=(
            f"Evidence-backed dataset collected {collected_at.date().isoformat()}; "
            f"{len(jobs)} dated relevant postings in the collection window."
        ),
        skills=sorted(
            mapped_skills,
            key=lambda skill: (-skill.required_mentions, skill.name.casefold()),
        ),
        sample_postings=postings,
        limitations=[
            "Roadmap demand uses dated relevant postings and exact requirement evidence only.",
            "Only skills already represented in the roadmap taxonomy are mapped into this profile; the full extracted taxonomy remains available in the market dataset exports.",
            "Documentation verification status is not evidence of employer demand.",
            *report.get("limitations", []),
        ],
    )
