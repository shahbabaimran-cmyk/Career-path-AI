"""HTTP endpoints for the market, assessment, and roadmap agents."""

import tempfile
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse

from agents.video_agent import video_agent, video_skill_topics
from agents.assessment import (
    AssessmentNotFoundError,
    AssessmentPersistenceError,
    get_assessment_questions,
    get_assessment_report,
    submit_assessment,
)
from agents.market_intelligence import MarketSourceError, SKILLS
from agents.supervisor import RoadmapAgentError, build_market_aligned_roadmap
from services.market.cache import (
    cache_market_dataset_profiles,
    get_cached_market_profile,
    refresh_all_market_profiles,
    refresh_cached_market_profile,
)
from services.market.market_dataset import (
    MarketDatasetError,
    collect_market_dataset,
    get_latest_market_dataset,
    get_market_dataset_export_path,
)
from services.market.market_profile_adapter import MarketProfileAdapterError
from services.market.audio_extraction import (
    MAX_SOURCE_BYTES,
    AudioExtractionError,
    extract_audio_chunks,
)
from services.market.transcript_extraction import (
    TranscriptExtractionError,
    extract_learning_module,
)
from services.market.public_captions import fetch_public_captions, video_id_from
from services.market.youtube_captions import CaptionSourceError
from services.market.transcript_store import (
    get_transcript,
    list_learning_modules,
    list_video_statuses,
    save_extraction_error,
    save_learning_modules,
    save_status,
    save_transcript,
)
from services.market.whisper_transcription import (
    TranscriptionError,
    media_sha256,
    transcribe_audio_chunks,
)
from app.agent_schemas import (
    AssessmentQuestions,
    AssessmentReport,
    AssessmentSubmission,
    CareerTrack,
    LearningModule,
    LearningResourcesResponse,
    MarketProfile,
    MarketRefreshResult,
    RoadmapAgentRequest,
    RoadmapAgentResult,
    VideoTranscript,
    YouTubeVideo,
)


router = APIRouter(prefix="/api/agents", tags=["agents"])


def _market_profile_for_assessment(track: CareerTrack) -> MarketProfile:
    profile = get_cached_market_profile(track)
    if profile is not None:
        return profile
    return refresh_cached_market_profile(track)


@router.get("/market/{track}", response_model=MarketProfile)
def latest_market_profile(track: CareerTrack) -> MarketProfile:
    try:
        profile = get_cached_market_profile(track)
    except (MarketDatasetError, MarketProfileAdapterError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if profile is None:
        raise HTTPException(
            status_code=404,
            detail="No market snapshot has been collected yet. Trigger a refresh.",
        )
    return profile


@router.post("/market/{track}/refresh", response_model=MarketProfile)
def refresh_market_profile(track: CareerTrack) -> MarketProfile:
    """Fetch current job evidence and cross-check mentioned technologies."""
    try:
        return refresh_cached_market_profile(track)
    except MarketSourceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/market/refresh-all", response_model=MarketRefreshResult)
def refresh_all_market_data() -> MarketRefreshResult:
    profiles, errors = refresh_all_market_profiles()
    if not profiles:
        detail = "; ".join(f"{track.value}: {message}" for track, message in errors.items())
        raise HTTPException(
            status_code=502,
            detail=detail or "No Pakistan market profile could be refreshed.",
        )
    return MarketRefreshResult(profiles=profiles, errors=errors)


@router.post("/market-dataset/refresh")
def refresh_market_dataset(
    window_days: int = Query(default=90, gt=0, le=365),
) -> dict:
    try:
        snapshot = collect_market_dataset(window_days)
        cache_market_dataset_profiles(snapshot)
    except (MarketDatasetError, MarketProfileAdapterError, OSError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {
        "snapshot_id": snapshot["snapshot_id"],
        "collected_at": snapshot["collected_at"],
        "report": snapshot["report"],
        "exports": snapshot["exports"],
    }


@router.post("/video-agent/{track}/run")
def run_video_agent(track: CareerTrack, allow_download: bool = False) -> dict:
    try:
        state = video_agent.invoke({"track": track, "allow_download": allow_download})
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Video agent failed: {exc}") from exc
    return {"log": state["log"], "skills": video_skill_topics(track)}


@router.get("/video-agent/{track}")
def video_agent_skills(track: CareerTrack) -> dict:
    return video_skill_topics(track)


@router.get("/video-transcript")
def public_video_transcript(url: str) -> dict:
    try:
        video_id = video_id_from(url)
        language, segments = fetch_public_captions(video_id)
    except CaptionSourceError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"video_id": video_id, "language": language, "segments": segments,
            "text": " ".join(s["text"] for s in segments)}


@router.get("/market-dataset/latest")
def latest_market_dataset() -> dict:
    try:
        snapshot = get_latest_market_dataset()
    except MarketDatasetError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if snapshot is None:
        raise HTTPException(
            status_code=404,
            detail="No job-market dataset has been collected yet.",
        )
    return {
        "snapshot_id": snapshot["snapshot_id"],
        "collected_at": snapshot["collected_at"],
        "report": snapshot["report"],
        "skills_by_track": snapshot["skills_by_track"],
        "exports": snapshot.get("exports", {}),
    }


@router.get("/market-dataset/export/{export_name}")
def download_market_dataset_export(export_name: str) -> FileResponse:
    media_types = {
        "json": "application/json",
        "jobs": "text/csv; charset=utf-8",
        "skill-demand": "text/csv; charset=utf-8",
        "skill-evidence": "text/csv; charset=utf-8",
    }
    try:
        path = get_market_dataset_export_path(export_name)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except OSError as exc:
        raise HTTPException(
            status_code=503,
            detail="The market dataset export could not be accessed.",
        ) from exc
    return FileResponse(
        path,
        media_type=media_types[export_name],
        filename=path.name,
    )


@router.get(
    "/learning-resources/{track}",
    response_model=LearningResourcesResponse,
)
def learning_resources(
    track: CareerTrack,
    assessment_id: UUID | None = None,
) -> LearningResourcesResponse:
    try:
        profile = get_cached_market_profile(track)
    except (MarketDatasetError, MarketProfileAdapterError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    videos_by_id: dict[str, YouTubeVideo] = {}
    if profile:
        videos_by_id.update(
            {video.video_id: video for video in profile.youtube_videos}
        )
    for record in list_video_statuses(track):
        videos_by_id[record["video_id"]] = YouTubeVideo(
            video_id=record["video_id"],
            title=record["title"],
            channel=record["channel"],
            url=record["video_url"],
            published_text=record["published_text"],
            description=record["description"],
            transcript_status=record["status"],
            transcript_language=record["language"],
            transcript_source=record["source"],
            transcript_error=record["extraction_error"] or record["error"],
        )

    assessment = None
    if assessment_id:
        try:
            assessment = get_assessment_report(assessment_id)
        except AssessmentNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except AssessmentPersistenceError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        if assessment.career_track != track:
            raise HTTPException(
                status_code=422,
                detail="Assessment career track does not match the requested resources.",
            )

    learner_levels = {
        skill.skill_id: skill.assessed_level
        for skill in assessment.skills
    } if assessment else {}
    market_skills = {
        skill.skill_id: skill
        for skill in profile.skills
    } if profile else {}
    learner_gap = {"beginner": 1.0, "intermediate": 0.6, "advanced": 0.2}
    ranked_modules: list[LearningModule] = []
    for module in list_learning_modules(track):
        score = 0.0
        for skill in module.skills_taught:
            market_skill = market_skills.get(skill.skill_id)
            demand = (
                market_skill.demand_frequency_percent / 100
                if market_skill
                else 0.0
            )
            gap = learner_gap.get(
                learner_levels.get(skill.skill_id, "beginner"),
                1.0,
            )
            score += (0.25 + demand) * gap
        ranked_modules.append(
            module.model_copy(update={"relevance_score": round(score, 3)})
        )
    ranked_modules.sort(key=lambda module: module.relevance_score, reverse=True)

    return LearningResourcesResponse(
        career_track=track,
        videos=list(videos_by_id.values()),
        modules=ranked_modules,
    )


@router.get(
    "/learning-resources/{track}/{video_id}/transcript",
    response_model=VideoTranscript,
)
def video_transcript(track: CareerTrack, video_id: str) -> VideoTranscript:
    record = get_transcript(track, video_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Transcript record was not found.")
    return VideoTranscript(
        video_id=record["video_id"],
        video_url=record["video_url"],
        status=record["status"],
        source=record["source"],
        language=record["language"],
        transcript_text=record["transcript_text"],
        segments=record["segments"],
        transcription_provider=record["transcription_provider"],
        transcription_model=record["transcription_model"],
        error=record["error"],
        extraction_error=record["extraction_error"],
    )


@router.post(
    "/learning-resources/{track}/{video_id}/transcribe",
    response_model=LearningResourcesResponse,
)
def transcribe_authorized_upload(
    track: CareerTrack,
    video_id: str,
    media: UploadFile = File(...),
    authorized: bool = Form(...),
) -> LearningResourcesResponse:
    record = get_transcript(track, video_id)
    if record is None:
        raise HTTPException(
            status_code=404,
            detail="Refresh market data first so this video is a known resource.",
        )
    video = YouTubeVideo(
        video_id=record["video_id"],
        title=record["title"],
        channel=record["channel"],
        url=record["video_url"],
        published_text=record["published_text"],
        description=record["description"],
    )
    if record.get("transcript_text"):
        return learning_resources(track)
    if not authorized:
        raise HTTPException(
            status_code=422,
            detail="Confirm you are authorized to process the uploaded media.",
        )
    save_status(track, video, status="transcribing")

    suffix = Path(media.filename or "").suffix
    if len(suffix) > 10 or any(
        character not in ".abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
        for character in suffix
    ):
        suffix = ""

    try:
        with tempfile.TemporaryDirectory(prefix="careerpath-transcript-") as temp_dir:
            temp_path = Path(temp_dir)
            source_path = temp_path / f"authorized-media{suffix}"
            total_bytes = 0
            with source_path.open("wb") as target:
                while True:
                    chunk = media.file.read(1024 * 1024)
                    if not chunk:
                        break
                    total_bytes += len(chunk)
                    if total_bytes > MAX_SOURCE_BYTES:
                        save_status(
                            track,
                            video,
                            status="upload_error",
                            error="The uploaded media exceeds the 1 GB limit.",
                        )
                        raise HTTPException(
                            status_code=413,
                            detail="The uploaded media exceeds the 1 GB limit.",
                        )
                    target.write(chunk)
            if total_bytes == 0:
                save_status(
                    track,
                    video,
                    status="upload_error",
                    error="Uploaded media is empty.",
                )
                raise HTTPException(status_code=422, detail="Uploaded media is empty.")
            chunks = extract_audio_chunks(
                source_path,
                temp_path / "audio",
                authorized=authorized,
            )
            transcript = transcribe_audio_chunks(chunks)
            save_transcript(
                track,
                video,
                source="authorized_upload",
                language=transcript.language,
                transcript_text=transcript.text,
                segments=transcript.segments,
                provider=transcript.provider,
                model=transcript.model,
                media_sha256=media_sha256(source_path),
            )
            taxonomy = [
                {"id": skill["id"], "name": skill["name"]}
                for skill in SKILLS[track]
            ]
            modules = []
            try:
                module = extract_learning_module(
                    track, video, transcript.segments, taxonomy
                )
                modules = [module] if module else []
                if modules:
                    save_learning_modules(track, video_id, modules)
                else:
                    save_extraction_error(
                        track,
                        video_id,
                        "No transcript-grounded learning module could be extracted.",
                    )
            except TranscriptExtractionError as exc:
                save_extraction_error(track, video_id, str(exc))
    except AudioExtractionError as exc:
        save_status(track, video, status="audio_error", error=str(exc))
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except TranscriptionError as exc:
        save_status(track, video, status="transcription_error", error=str(exc))
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    finally:
        media.file.close()

    return learning_resources(track)


@router.get(
    "/assessment/{track}/questions",
    response_model=AssessmentQuestions,
)
def assessment_questions(track: CareerTrack) -> AssessmentQuestions:
    try:
        profile = _market_profile_for_assessment(track)
    except MarketSourceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except (MarketDatasetError, MarketProfileAdapterError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    try:
        return get_assessment_questions(track, market_profile=profile)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/assessment", response_model=AssessmentReport)
def create_assessment(submission: AssessmentSubmission) -> AssessmentReport:
    try:
        profile = _market_profile_for_assessment(submission.career_track)
        return submit_assessment(submission, market_profile=profile)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except AssessmentPersistenceError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except MarketSourceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except (MarketDatasetError, MarketProfileAdapterError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/roadmap", response_model=RoadmapAgentResult)
def generate_agent_roadmap(request: RoadmapAgentRequest) -> RoadmapAgentResult:
    try:
        assessment = get_assessment_report(request.assessment_id)
    except AssessmentNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except AssessmentPersistenceError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    try:
        profile = get_cached_market_profile(request.career_track)
        if profile is None:
            profile = refresh_cached_market_profile(request.career_track)
        return build_market_aligned_roadmap(
            request.career_track,
            assessment,
            request.available_study_minutes_per_day,
            market_profile=profile,
            career_goal_title=request.career_goal_title,
            video_topics=video_skill_topics(request.career_track),
        )
    except MarketSourceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except (MarketDatasetError, MarketProfileAdapterError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except RoadmapAgentError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
