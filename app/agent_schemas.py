"""Shared request and response contracts for the initial agent workflow."""

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import Field, model_validator

from app.roadmap.schemas import RoadmapGenerationOutput, SkillLevel, RoadmapSchema


class CareerTrack(StrEnum):
    WEB_DEVELOPMENT = "web_development"
    ML_AI_ENGINEERING = "ml_ai_engineering"


class EvidenceCategory(StrEnum):
    JOB_POSTING = "job_posting"
    OFFICIAL_DOCUMENTATION = "official_documentation"
    TECHNICAL_DOCUMENTATION = "technical_documentation"
    GITHUB_REPOSITORY = "github_repository"
    YOUTUBE_TRANSCRIPT = "youtube_transcript"


class Reliability(StrEnum):
    PRIMARY = "primary"
    REPUTABLE = "reputable"
    UNASSESSED = "unassessed"


class TechnologyStatus(StrEnum):
    PRODUCTION_READY = "production_ready"
    WIDELY_ADOPTED = "widely_adopted"
    EMERGING_PUBLICLY_USABLE = "emerging_publicly_usable"
    EXPERIMENTAL = "experimental"
    DEPRECATED_OR_OUTDATED = "deprecated_or_outdated"
    UNVERIFIED = "unverified"


class EvidenceRecord(RoadmapSchema):
    title: str = Field(min_length=1)
    url: str = Field(min_length=1)
    category: EvidenceCategory
    publication_date: datetime | None = None
    retrieved_at: datetime
    extracted_information: str = Field(min_length=1)
    associated_skills: list[str] = Field(default_factory=list)
    reliability: Reliability


class JobPostingRecord(RoadmapSchema):
    title: str = Field(min_length=1)
    company: str = Field(min_length=1)
    location: str = Field(min_length=1)
    experience_level: str = Field(min_length=1)
    required_skills: list[str] = Field(default_factory=list)
    preferred_skills: list[str] = Field(default_factory=list)
    alternative_skills: list[str] = Field(default_factory=list)
    unspecified_skills: list[str] = Field(default_factory=list)
    requirements_text: str = ""
    source_provider: str = "Mustakbil.com"
    posted_at: datetime | None = None
    source_url: str = Field(min_length=1)


class MarketSkillRecord(RoadmapSchema):
    skill_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    relevant_postings: int = Field(ge=0)
    postings_mentioning: int = Field(ge=0)
    demand_frequency_percent: float = Field(ge=0, le=100)
    independent_companies: int = Field(ge=0)
    required_mentions: int = Field(ge=0)
    preferred_mentions: int = Field(ge=0)
    alternative_mentions: int = Field(default=0, ge=0)
    experience_levels: list[str] = Field(default_factory=list)
    technology_status: TechnologyStatus
    verification: str = Field(min_length=1)
    confidence: str = Field(min_length=1)
    evidence: list[EvidenceRecord] = Field(default_factory=list)
    learning_topics: list[str] = Field(default_factory=list)


class YouTubeVideo(RoadmapSchema):
    video_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    channel: str = Field(min_length=1)
    url: str = Field(min_length=1)
    published_text: str | None = None
    description: str | None = None
    transcript_status: str = "not_checked"
    transcript_language: str | None = None
    transcript_source: str | None = None
    transcript_error: str | None = None
    transcript_skill_ids: list[str] = Field(default_factory=list)
    transcript_topics: list[str] = Field(default_factory=list)
    transcript_topics_by_skill: dict[str, list[str]] = Field(default_factory=dict)


class TranscriptCitation(RoadmapSchema):
    start_seconds: float = Field(ge=0)
    end_seconds: float = Field(ge=0)
    quote: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_time_range(self) -> "TranscriptCitation":
        if self.end_seconds < self.start_seconds:
            raise ValueError("Transcript citation end must not precede its start.")
        return self


class TranscriptClaim(RoadmapSchema):
    text: str = Field(min_length=1)
    evidence: list[TranscriptCitation] = Field(min_length=1)


class TranscriptSkillMatch(RoadmapSchema):
    skill_id: str = Field(min_length=1)
    evidence: list[TranscriptCitation] = Field(min_length=1)


class LearningModule(RoadmapSchema):
    module_id: UUID
    career_track: CareerTrack
    video_id: str = Field(min_length=1)
    video_title: str = Field(min_length=1)
    video_url: str = Field(min_length=1)
    skills_taught: list[TranscriptSkillMatch] = Field(default_factory=list)
    main_topics: list[TranscriptClaim] = Field(default_factory=list)
    technical_concepts: list[TranscriptClaim] = Field(default_factory=list)
    prerequisites: list[TranscriptSkillMatch] = Field(default_factory=list)
    practical_examples: list[TranscriptClaim] = Field(default_factory=list)
    learning_objectives: list[TranscriptClaim] = Field(default_factory=list)
    estimated_difficulty: SkillLevel | None = None
    difficulty_evidence: list[TranscriptCitation] = Field(default_factory=list)
    relevant_roadmap_phase: int | None = Field(default=None, ge=1)
    phase_evidence: list[TranscriptCitation] = Field(default_factory=list)
    relevance_score: float = Field(default=0, ge=0)


class TranscriptSegment(RoadmapSchema):
    start_seconds: float = Field(ge=0)
    end_seconds: float = Field(ge=0)
    text: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_time_range(self) -> "TranscriptSegment":
        if self.end_seconds < self.start_seconds:
            raise ValueError("Transcript segment end must not precede its start.")
        return self


class VideoTranscript(RoadmapSchema):
    video_id: str = Field(min_length=1)
    video_url: str = Field(min_length=1)
    status: str = Field(min_length=1)
    source: str | None = None
    language: str | None = None
    transcript_text: str | None = None
    segments: list[TranscriptSegment] = Field(default_factory=list)
    transcription_provider: str | None = None
    transcription_model: str | None = None
    error: str | None = None
    extraction_error: str | None = None


class LearningResourcesResponse(RoadmapSchema):
    career_track: CareerTrack
    videos: list[YouTubeVideo] = Field(default_factory=list)
    modules: list[LearningModule] = Field(default_factory=list)


class MarketProfile(RoadmapSchema):
    snapshot_id: str = Field(min_length=1)
    career_track: CareerTrack
    country_code: str = "PK"
    collected_at: datetime
    last_successful_collection_at: datetime
    source_name: str = Field(min_length=1)
    web_search_status: str = "not configured"
    youtube_status: str = "not configured"
    transcript_status: str = "not checked"
    youtube_videos: list[YouTubeVideo] = Field(default_factory=list)
    scheduled_refresh_interval_hours: int = Field(default=24, gt=0)
    dataset_size: int = Field(ge=0)
    duplicate_postings_removed: int = Field(ge=0)
    freshness_status: str = Field(min_length=1)
    skills: list[MarketSkillRecord] = Field(default_factory=list)
    sample_postings: list[JobPostingRecord] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class MarketRefreshResult(RoadmapSchema):
    profiles: list[MarketProfile] = Field(default_factory=list)
    errors: dict[CareerTrack, str] = Field(default_factory=dict)


class AssessmentQuestion(RoadmapSchema):
    question_id: str = Field(min_length=1)
    skill_id: str = Field(min_length=1)
    skill_name: str = Field(min_length=1)
    prompt: str = Field(min_length=1)
    options: dict[str, str] = Field(min_length=2)


class AssessmentQuestions(RoadmapSchema):
    career_track: CareerTrack
    questions: list[AssessmentQuestion] = Field(min_length=1)
    market_snapshot_id: str | None = None
    market_skill_ids: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class AssessmentSubmission(RoadmapSchema):
    career_track: CareerTrack
    answers: dict[str, str]
    market_snapshot_id: str | None = None


class AssessedSkill(RoadmapSchema):
    skill_id: str = Field(min_length=1)
    skill_name: str = Field(min_length=1)
    correct_answers: int = Field(ge=0)
    question_count: int = Field(gt=0)
    assessed_level: SkillLevel
    confidence: float = Field(ge=0, le=1)


class AssessmentReport(RoadmapSchema):
    assessment_id: UUID
    career_track: CareerTrack
    assessed_at: datetime
    skills: list[AssessedSkill] = Field(min_length=1)
    market_snapshot_id: str | None = None
    limitations: list[str] = Field(default_factory=list)


class RoadmapAgentRequest(RoadmapSchema):
    assessment_id: UUID
    career_track: CareerTrack
    available_study_minutes_per_day: int = Field(gt=0, le=1440)
    career_goal_title: str | None = Field(default=None, min_length=1, max_length=120)


class RoadmapAgentResult(RoadmapSchema):
    roadmap: RoadmapGenerationOutput
    market_profile: MarketProfile
    assessment: AssessmentReport
    prioritized_skills: list[str] = Field(default_factory=list)
    prioritization_note: str = Field(min_length=1)
