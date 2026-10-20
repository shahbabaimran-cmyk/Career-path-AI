from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class SkillLevel(StrEnum):
    BEGINNER = "beginner"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"


class RoadmapSchema(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def normalize_career_goal_title(value: str) -> str:
    """Trim a career-goal title and collapse repeated whitespace."""
    return " ".join(value.split())


class MarketSkillRequirement(RoadmapSchema):
    skill_id: str = Field(min_length=1, description="Stable identifier from the market skill catalogue.")
    name: str = Field(min_length=1, description="Human-readable skill name.")
    required_level: SkillLevel


class MarketContext(RoadmapSchema):
    snapshot_id: str = Field(min_length=1, description="Identifier for the source market snapshot.")
    required_skills: list[MarketSkillRequirement] = Field(min_length=1)


class RoadmapGenerationInput(RoadmapSchema):
    career_goal: str = Field(min_length=1, max_length=200)
    current_skills: list[str] = Field(default_factory=list, max_length=100)
    current_skill_level: SkillLevel
    available_study_minutes_per_day: int = Field(gt=0, le=1440)
    market_context: MarketContext | None = None
    assessment_evidence_ids: list[str] = Field(default_factory=list)

    @field_validator("career_goal")
    @classmethod
    def clean_career_goal(cls, value: str) -> str:
        normalized = normalize_career_goal_title(value)
        if not normalized:
            raise ValueError("career_goal must not be blank")
        return normalized

    @field_validator("current_skills")
    @classmethod
    def clean_current_skills(cls, skills: list[str]) -> list[str]:
        normalized = [normalize_career_goal_title(skill) for skill in skills]
        if any(not skill for skill in normalized):
            raise ValueError("current_skills must not contain blank values")
        if len({skill.casefold() for skill in normalized}) != len(normalized):
            raise ValueError("current_skills must not contain duplicates")
        return normalized


class RoadmapSkill(RoadmapSchema):
    name: str = Field(min_length=1)
    topics: list[str] = Field(min_length=1)
    prerequisites: list[str] = Field(default_factory=list)
    market_skill_id: str | None = None
    resource_refs: list[str] = Field(default_factory=list)

    @field_validator("name", "topics", "prerequisites", "resource_refs")
    @classmethod
    def reject_blank_text(cls, value: str | list[str]) -> str | list[str]:
        values = [value] if isinstance(value, str) else value
        if any(not item.strip() for item in values):
            raise ValueError("values must not be blank")
        return normalize_career_goal_title(value) if isinstance(value, str) else [
            normalize_career_goal_title(item) for item in values
        ]


class PortfolioTask(RoadmapSchema):
    title: str = Field(min_length=1)
    description: str = Field(min_length=1)
    related_skills: list[str] = Field(default_factory=list)


class RoadmapPhase(RoadmapSchema):
    phase_id: UUID = Field(default_factory=uuid4)
    order: int = Field(ge=1)
    title: str = Field(min_length=1)
    skills: list[RoadmapSkill] = Field(min_length=1)
    estimated_duration_days: int = Field(gt=0)
    portfolio_tasks: list[PortfolioTask] = Field(default_factory=list)


class RoadmapGenerationOutput(RoadmapSchema):
    roadmap_id: UUID = Field(default_factory=uuid4)
    version: int = Field(default=1, ge=1)
    based_on_version: int | None = Field(default=None, ge=1)
    career_goal_title: str = Field(min_length=1, max_length=200)
    phases: list[RoadmapPhase] = Field(min_length=1)
    market_snapshot_id: str | None = None
    assessment_evidence_ids: list[str] = Field(default_factory=list)
    generated_at: datetime
    change_summary: str | None = None

    @field_validator("career_goal_title")
    @classmethod
    def clean_career_goal_title(cls, value: str) -> str:
        normalized = normalize_career_goal_title(value)
        if not normalized:
            raise ValueError("career_goal_title must not be blank")
        return normalized

    @model_validator(mode="after")
    def validate_version_and_phase_order(self) -> "RoadmapGenerationOutput":
        if self.based_on_version is not None and self.based_on_version >= self.version:
            raise ValueError("based_on_version must be less than version")
        expected_orders = list(range(1, len(self.phases) + 1))
        actual_orders = [phase.order for phase in self.phases]
        if actual_orders != expected_orders:
            raise ValueError("phases must be ordered consecutively starting at 1")
        return self
