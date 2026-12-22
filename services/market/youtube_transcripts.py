"""Orchestrate authorized caption retrieval, transcript reuse, and extraction."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any, Iterable

from app.agent_schemas import CareerTrack, LearningModule, YouTubeVideo
from services.market.transcript_extraction import (
    TranscriptExtractionError,
    extract_learning_module,
)
from services.market.transcript_store import (
    get_any_transcript,
    get_transcript,
    save_extraction_error,
    save_learning_modules,
    save_status,
    save_transcript,
)
from services.market.public_captions import fetch_public_captions
from services.market.youtube_captions import (
    CaptionSourceError,
    fetch_authorized_captions,
)


def _module_topics(
    modules: list[LearningModule],
    valid_skill_ids: set[str],
) -> tuple[list[str], list[str], dict[str, list[str]]]:
    topics: list[str] = []
    skill_ids: list[str] = []
    by_skill: dict[str, list[str]] = {}
    for module in modules:
        module_skills = [
            match.skill_id
            for match in module.skills_taught
            if match.skill_id in valid_skill_ids
        ]
        for skill_id in module_skills:
            if skill_id not in skill_ids:
                skill_ids.append(skill_id)
        for claim in [*module.main_topics, *module.technical_concepts]:
            if claim.text not in topics:
                topics.append(claim.text)
            for skill_id in module_skills:
                skill_topics = by_skill.setdefault(skill_id, [])
                if claim.text not in skill_topics and len(skill_topics) < 6:
                    skill_topics.append(claim.text)
    return skill_ids, topics[:8], by_skill


def _read_modules(record: dict[str, Any]) -> list[LearningModule]:
    modules = []
    for value in record.get("modules", []):
        try:
            modules.append(LearningModule.model_validate(value))
        except (TypeError, ValueError):
            continue
    return modules


def _process_video(
    track: CareerTrack,
    video: YouTubeVideo,
    skills: list[dict],
    valid_skill_ids: set[str],
) -> YouTubeVideo:
    record = get_transcript(track, video.video_id)
    if not record or not record.get("transcript_text"):
        reusable = get_any_transcript(video.video_id)
        if reusable:
            save_transcript(
                track,
                video,
                source=reusable["source"],
                language=reusable["language"],
                transcript_text=reusable["transcript_text"],
                segments=reusable["segments"],
                provider=reusable["transcription_provider"],
                model=reusable["transcription_model"],
                media_sha256=reusable["media_sha256"],
            )
            record = get_transcript(track, video.video_id)
    if record and record.get("transcript_text"):
        transcript_segments = record.get("segments", [])
        modules = _read_modules(record)
        if not modules and transcript_segments:
            try:
                module = extract_learning_module(
                    track, video, transcript_segments, skills
                )
                modules = [module] if module else []
                if modules:
                    save_learning_modules(track, video.video_id, modules)
                else:
                    save_extraction_error(
                        track,
                        video.video_id,
                        "No transcript-grounded learning module could be extracted.",
                    )
            except TranscriptExtractionError as exc:
                save_extraction_error(track, video.video_id, str(exc))
        skill_ids, topics, topics_by_skill = _module_topics(
            modules, valid_skill_ids
        )
        return video.model_copy(
            update={
                "transcript_status": "available",
                "transcript_language": record.get("language"),
                "transcript_source": record.get("source"),
                "transcript_error": record.get("extraction_error")
                or record.get("error"),
                "transcript_skill_ids": skill_ids,
                "transcript_topics": topics,
                "transcript_topics_by_skill": topics_by_skill,
            }
        )

    save_status(track, video, status="checking")
    try:
        result = fetch_authorized_captions(video.video_id)
        source, language = result.source, result.language
        segments = [
            {"start_seconds": float(s["start_seconds"]), "end_seconds": float(s["end_seconds"]), "text": str(s["text"])}
            for s in result.segments
        ]
    except CaptionSourceError:
        try:
            language, segments = fetch_public_captions(video.video_id)
            source = "youtube_public_captions"
        except CaptionSourceError as exc:
            save_status(track, video, status="unavailable", error=str(exc))
            return video.model_copy(
                update={"transcript_status": "unavailable", "transcript_error": str(exc)}
            )
    transcript_text = " ".join(segment["text"] for segment in segments)
    save_transcript(
        track,
        video,
        source=source,
        language=language,
        transcript_text=transcript_text,
        segments=segments,
    )
    modules: list[LearningModule] = []
    try:
        module = extract_learning_module(track, video, segments, skills)
        modules = [module] if module else []
        if modules:
            save_learning_modules(track, video.video_id, modules)
        else:
            save_extraction_error(
                track,
                video.video_id,
                "No transcript-grounded learning module could be extracted.",
            )
    except TranscriptExtractionError as exc:
        save_extraction_error(track, video.video_id, str(exc))

    skill_ids, topics, topics_by_skill = _module_topics(
        modules, valid_skill_ids
    )
    return video.model_copy(
        update={
            "transcript_status": "available",
            "transcript_language": language,
            "transcript_source": source,
            "transcript_error": None if modules else "Learning module extraction unavailable.",
            "transcript_skill_ids": skill_ids,
            "transcript_topics": topics,
            "transcript_topics_by_skill": topics_by_skill,
        }
    )


def enrich_video_transcripts(
    videos: list[YouTubeVideo],
    skills: Iterable[dict],
    track: CareerTrack,
) -> tuple[list[YouTubeVideo], dict[str, list[str]], str]:
    """Use only owner-authorized YouTube captions; never fetch video audio."""
    if not videos:
        return [], {}, "no recent videos to check for owner-authorized captions"
    skill_list = list(skills)
    valid_skill_ids = {str(skill["id"]) for skill in skill_list}
    with ThreadPoolExecutor(max_workers=3) as pool:
        enriched = list(
            pool.map(
                lambda video: _process_video(
                    track, video, skill_list, valid_skill_ids
                ),
                videos,
            )
        )

    topics_by_skill: dict[str, list[str]] = {}
    for video in enriched:
        for skill_id, video_topics in video.transcript_topics_by_skill.items():
            topics = topics_by_skill.setdefault(skill_id, [])
            for topic in video_topics:
                if topic not in topics and len(topics) < 6:
                    topics.append(topic)

    available = sum(video.transcript_status == "available" for video in enriched)
    extracted = sum(bool(video.transcript_topics) for video in enriched)
    return (
        enriched,
        topics_by_skill,
        (
            f"{available}/{len(enriched)} recent videos have "
            f"captions; {extracted} produced learning topics"
        ),
    )
