
from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)


# ============================================================
# Shared base and enums
# ============================================================

class SkillLevel(StrEnum):
    BEGINNER = "beginner"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"


class EvidenceSource(StrEnum):
    ASSESSMENT = "assessment"
    SELF_REPORTED = "self_reported"
    PROJECT = "project"


class RoadmapSchema(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )


def normalize_text(value: str) -> str:
    """Trim text and collapse repeated whitespace."""
    return " ".join(value.split())


# ============================================================
# Market intelligence contract
# ============================================================

class MarketSkillRequirement(RoadmapSchema):
    skill_id: str = Field(
        min_length=1,
        description="Stable ID from the market skill catalogue.",
    )
    name: str = Field(min_length=1)
    required_level: SkillLevel
    importance: str = Field(
        default="high",
        description="Importance of this skill for the target role.",
    )


class MarketContext(RoadmapSchema):
    snapshot_id: str = Field(min_length=1)
    target_role: str = Field(min_length=1)
    required_skills: list[MarketSkillRequirement] = Field(
        min_length=1
    )
    collected_at: datetime | None = None
    source_refs: list[str] = Field(default_factory=list)


# ============================================================
# Learner and assessment contract
# ============================================================

class LearnerSkillEvidence(RoadmapSchema):
    skill_id: str = Field(min_length=1)
    skill_name: str = Field(min_length=1)
    assessed_level: SkillLevel
    confidence: float = Field(ge=0.0, le=1.0)
    source: EvidenceSource
    evidence_id: str | None = None


class LearnerCompetency(RoadmapSchema):
    learner_id: str | None = None
    skills: list[LearnerSkillEvidence] = Field(
        default_factory=list
    )
    evidence_ids: list[str] = Field(default_factory=list)


# ============================================================
# Roadmap generation input
# ============================================================

class RoadmapGenerationInput(RoadmapSchema):
    career_goal: str = Field(min_length=1, max_length=200)
    current_skills: list[str] = Field(
        default_factory=list,
        max_length=100,
    )
    current_skill_level: SkillLevel
    available_study_minutes_per_day: int = Field(
        gt=0,
        le=1440,
    )
    market_context: MarketContext | None = None
    learner_competency: LearnerCompetency | None = None
    assessment_evidence_ids: list[str] = Field(
        default_factory=list
    )

    @field_validator("career_goal")
    @classmethod
    def clean_career_goal(cls, value: str) -> str:
        normalized = normalize_text(value)
        if not normalized:
            raise ValueError("career_goal must not be blank")
        return normalized

    @field_validator("current_skills")
    @classmethod
    def clean_current_skills(
        cls,
        skills: list[str],
    ) -> list[str]:
        normalized = [normalize_text(skill) for skill in skills]

        if any(not skill for skill in normalized):
            raise ValueError(
                "current_skills must not contain blank values"
            )

        if len({skill.casefold() for skill in normalized}) != len(
            normalized
        ):
            raise ValueError(
                "current_skills must not contain duplicates"
            )

        return normalized


# ============================================================
# Resource contract
# ============================================================

class LearningResource(RoadmapSchema):
    resource_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    url: str = Field(min_length=1)
    resource_type: str = Field(
        min_length=1,
        description="For example: video, article, course, or docs.",
    )
    skill_ids: list[str] = Field(default_factory=list)


# ============================================================
# Roadmap content
# ============================================================

class RoadmapSkill(RoadmapSchema):
    skill_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    topics: list[str] = Field(min_length=1)

    # Each prerequisite refers to another RoadmapSkill.skill_id.
    prerequisites: list[str] = Field(default_factory=list)

    market_skill_id: str | None = None
    resource_refs: list[str] = Field(default_factory=list)

    @field_validator("name", "topics", "prerequisites", "resource_refs")
    @classmethod
    def normalize_text_fields(
        cls,
        value: str | list[str],
    ) -> str | list[str]:
        if isinstance(value, str):
            normalized = normalize_text(value)
            if not normalized:
                raise ValueError("value must not be blank")
            return normalized

        normalized = [normalize_text(item) for item in value]
        if any(not item for item in normalized):
            raise ValueError("values must not be blank")
        return normalized


class PortfolioTask(RoadmapSchema):
    title: str = Field(min_length=1)
    description: str = Field(min_length=1)
    related_skill_ids: list[str] = Field(default_factory=list)


class RoadmapPhase(RoadmapSchema):
    phase_id: UUID = Field(default_factory=uuid4)
    order: int = Field(ge=1)
    title: str = Field(min_length=1)
    skills: list[RoadmapSkill] = Field(min_length=1)
    estimated_duration_days: int = Field(gt=0)
    portfolio_tasks: list[PortfolioTask] = Field(
        default_factory=list
    )


# ============================================================
# Roadmap generation output
# ============================================================

class RoadmapGenerationOutput(RoadmapSchema):
    roadmap_id: UUID = Field(default_factory=uuid4)
    version: int = Field(default=1, ge=1)
    based_on_version: int | None = Field(default=None, ge=1)

    career_goal_title: str = Field(min_length=1, max_length=200)
    phases: list[RoadmapPhase] = Field(min_length=1)

    market_snapshot_id: str | None = None
    assessment_evidence_ids: list[str] = Field(
        default_factory=list
    )
    generated_at: datetime
    change_summary: str | None = None

    @field_validator("career_goal_title")
    @classmethod
    def clean_career_goal_title(cls, value: str) -> str:
        normalized = normalize_text(value)
        if not normalized:
            raise ValueError(
                "career_goal_title must not be blank"
            )
        return normalized

    @model_validator(mode="after")
    def validate_roadmap(self) -> "RoadmapGenerationOutput":
        if (
            self.based_on_version is not None
            and self.based_on_version >= self.version
        ):
            raise ValueError(
                "based_on_version must be less than version"
            )

        expected_orders = list(range(1, len(self.phases) + 1))
        actual_orders = [phase.order for phase in self.phases]

        if actual_orders != expected_orders:
            raise ValueError(
                "phases must be ordered consecutively starting at 1"
            )

        all_skills = [
            skill
            for phase in self.phases
            for skill in phase.skills
        ]
        skill_ids = [skill.skill_id for skill in all_skills]
        known_skill_ids = set(skill_ids)

        if len(skill_ids) != len(known_skill_ids):
            raise ValueError(
                "skill_id values must be unique within a roadmap"
            )

        for skill in all_skills:
            if skill.skill_id in skill.prerequisites:
                raise ValueError(
                    "A skill cannot be its own prerequisite"
                )

            unknown = set(skill.prerequisites) - known_skill_ids
            if unknown:
                raise ValueError(
                    f"Unknown prerequisite IDs: {sorted(unknown)}"
                )

        return self
