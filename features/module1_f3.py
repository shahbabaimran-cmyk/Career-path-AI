"""Adapt roadmap topics to supplied per-skill competency evidence."""

from datetime import UTC, datetime
from typing import TypeVar

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.roadmap.schemas import (
    RoadmapGenerationOutput,
    RoadmapSkill,
    SkillLevel,
)


_LEVEL_ORDER = (
    SkillLevel.BEGINNER,
    SkillLevel.INTERMEDIATE,
    SkillLevel.ADVANCED,
)
_Value = TypeVar("_Value")


def _normalize_key(value: str) -> str:
    return " ".join(value.split()).casefold()


class CompetencyAdaptationInput(BaseModel):
    """Module-local context; shared roadmap schemas remain unchanged."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    roadmap: RoadmapGenerationOutput
    competency_by_skill: dict[str, SkillLevel | None] = Field(default_factory=dict)
    required_competency_by_skill: dict[str, SkillLevel] = Field(default_factory=dict)
    learning_steps_by_skill: dict[str, dict[SkillLevel, list[str]]] = Field(
        default_factory=dict
    )
    completed_steps_by_skill: dict[str, list[str]] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_context(self) -> "CompetencyAdaptationInput":
        mappings = (
            self.competency_by_skill,
            self.required_competency_by_skill,
            self.learning_steps_by_skill,
            self.completed_steps_by_skill,
        )
        for mapping in mappings:
            normalized_keys = [_normalize_key(key) for key in mapping]
            if any(not key for key in normalized_keys):
                raise ValueError("skill keys must not be blank")
            if len(set(normalized_keys)) != len(normalized_keys):
                raise ValueError("skill keys must be unique ignoring case and whitespace")

        for skill_levels in self.learning_steps_by_skill.values():
            for steps in skill_levels.values():
                if any(not step.strip() for step in steps):
                    raise ValueError("learning steps must not be blank")

        if any(
            not step.strip()
            for steps in self.completed_steps_by_skill.values()
            for step in steps
        ):
            raise ValueError("completed steps must not be blank")

        return self


def _normalized_mapping(mapping: dict[str, _Value]) -> dict[str, _Value]:
    return {_normalize_key(key): value for key, value in mapping.items()}


def _skill_key(skill: RoadmapSkill) -> str:
    return _normalize_key(skill.market_skill_id or skill.name)


def _unique_steps(steps: list[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for step in steps:
        normalized = _normalize_key(step)
        if normalized not in seen:
            result.append(step)
            seen.add(normalized)
    return result


def _levels_to_close_gap(
    competency: SkillLevel,
    required: SkillLevel,
) -> tuple[SkillLevel, ...]:
    learner_index = _LEVEL_ORDER.index(competency)
    required_index = _LEVEL_ORDER.index(required)
    if learner_index > required_index:
        return ()
    return _LEVEL_ORDER[learner_index : required_index + 1]


def adapt_roadmap_to_competency(
    context: CompetencyAdaptationInput,
) -> RoadmapGenerationOutput:
    """Return a versioned roadmap adapted to each skill's competency gap.

    Skill mappings use ``market_skill_id`` when present, otherwise the
    whitespace-normalized, case-insensitive skill name. Learners below the
    required level receive supplied steps at every level from their current
    level through the required level. Learners at the required level receive
    that level's steps. Learners above the requirement retain their roadmap
    unchanged. Missing competency, requirement, or any required learning-step
    tier leaves that skill's existing topics unchanged.

    Completed topic text is retained in the returned roadmap. Completion
    status itself remains caller-owned because the shared schema has no
    progress fields.
    """
    roadmap = context.roadmap
    roadmap_id = roadmap.roadmap_id
    phase_ids = [phase.phase_id for phase in roadmap.phases]
    competencies = _normalized_mapping(context.competency_by_skill)
    requirements = _normalized_mapping(context.required_competency_by_skill)
    learning_steps = _normalized_mapping(context.learning_steps_by_skill)
    completed_steps = _normalized_mapping(context.completed_steps_by_skill)

    roadmap_data = roadmap.model_dump(mode="python")
    updated_phases = []
    changed = False

    for phase in roadmap.phases:
        phase_data = phase.model_dump(mode="python")
        updated_skills = []

        for skill in phase.skills:
            skill_data = skill.model_dump(mode="python")
            key = _skill_key(skill)
            competency = competencies.get(key)
            required = requirements.get(key)
            available_steps = learning_steps.get(key, {})
            completed = completed_steps.get(key, [])

            if competency is None or required is None:
                updated_skills.append(skill_data)
                continue

            levels = _levels_to_close_gap(competency, required)
            if not levels:
                updated_skills.append(skill_data)
                continue

            if any(not available_steps.get(level) for level in levels):
                updated_skills.append(skill_data)
                continue

            candidate_steps = [
                step
                for level in levels
                for step in available_steps[level]
            ]
            completed_keys = {_normalize_key(step) for step in completed}
            preserved = [
                topic for topic in skill.topics if _normalize_key(topic) in completed_keys
            ]
            preserved.extend(
                step
                for step in completed
                if _normalize_key(step)
                not in {_normalize_key(topic) for topic in preserved}
            )
            adapted_topics = _unique_steps([*preserved, *candidate_steps])
            if adapted_topics != skill.topics:
                changed = True
                skill_data["topics"] = adapted_topics

            updated_skills.append(skill_data)

        phase_data["skills"] = updated_skills
        updated_phases.append(phase_data)

    if changed:
        roadmap_data["phases"] = updated_phases
        roadmap_data["version"] = roadmap.version + 1
        roadmap_data["based_on_version"] = roadmap.version
        roadmap_data["generated_at"] = datetime.now(UTC)
        roadmap_data["change_summary"] = (
            "Learning topics adapted to supplied competency data."
        )

    roadmap_data["roadmap_id"] = roadmap_id
    for phase_data, phase_id in zip(updated_phases or roadmap_data["phases"], phase_ids):
        phase_data["phase_id"] = phase_id

    adapted = RoadmapGenerationOutput.model_validate(roadmap_data)
    if adapted.roadmap_id != roadmap_id:
        raise RuntimeError("Roadmap adaptation changed the roadmap ID")
    if [phase.phase_id for phase in adapted.phases] != phase_ids:
        raise RuntimeError("Roadmap adaptation changed a phase ID")
    return adapted
