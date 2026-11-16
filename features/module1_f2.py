"""Adapt only market-affected roadmap sections and their learning materials."""

from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.roadmap.schemas import (
    LearningResource,
    MarketContext,
    MarketSkillRequirement,
    PortfolioTask,
    RoadmapGenerationOutput,
    RoadmapSkill,
)


class MarketAssessment(BaseModel):
    """Assessment content associated with one market skill."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    assessment_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    description: str = Field(min_length=1)
    assessment_type: str = Field(min_length=1)


class SkillLearningMaterials(BaseModel):
    """Resources, assessments, and practice tasks associated with a skill."""

    model_config = ConfigDict(extra="forbid")

    resources: list[LearningResource] = Field(default_factory=list)
    assessments: list[MarketAssessment] = Field(default_factory=list)
    practices: list[PortfolioTask] = Field(default_factory=list)


class RegeneratedMarketSkill(BaseModel):
    """Replacement content for an added or changed market requirement."""

    model_config = ConfigDict(extra="forbid")

    skill: RoadmapSkill
    phase_order: int | None = Field(default=None, ge=1)
    learning_materials: SkillLearningMaterials = Field(
        default_factory=SkillLearningMaterials
    )


class MarketRoadmapAdaptationInput(BaseModel):
    """Inputs needed to compare market snapshots and apply a partial update."""

    model_config = ConfigDict(extra="forbid")

    roadmap: RoadmapGenerationOutput
    previous_market_context: MarketContext
    current_market_context: MarketContext
    learning_materials_by_skill_id: dict[str, SkillLearningMaterials] = Field(
        default_factory=dict
    )
    regenerated_skills_by_market_id: dict[str, RegeneratedMarketSkill] = Field(
        default_factory=dict
    )

    @model_validator(mode="after")
    def validate_context(self) -> "MarketRoadmapAdaptationInput":
        if (
            self.previous_market_context.target_role.casefold()
            != self.current_market_context.target_role.casefold()
        ):
            raise ValueError(
                "market adaptation requires the same target role in both snapshots"
            )

        for mapping_name, mapping in (
            ("learning materials", self.learning_materials_by_skill_id),
            ("regenerated skills", self.regenerated_skills_by_market_id),
        ):
            if any(not key.strip() for key in mapping):
                raise ValueError(f"{mapping_name} keys must not be blank")

        return self


def _requirements_by_id(
    context: MarketContext,
) -> dict[str, MarketSkillRequirement]:
    requirements = {
        requirement.skill_id: requirement for requirement in context.required_skills
    }
    if len(requirements) != len(context.required_skills):
        raise ValueError("market skill IDs must be unique within each snapshot")
    return requirements


def _market_skill_id(skill: RoadmapSkill) -> str:
    return skill.market_skill_id or skill.skill_id


def _skill_positions(
    roadmap: RoadmapGenerationOutput,
) -> dict[str, tuple[int, RoadmapSkill]]:
    positions = {}
    for phase in roadmap.phases:
        for skill in phase.skills:
            market_id = _market_skill_id(skill)
            if market_id in positions:
                raise ValueError(
                    f"roadmap contains multiple skills for market skill '{market_id}'"
                )
            positions[market_id] = (phase.order, skill)
    return positions


def _changed_market_skill_ids(
    previous: dict[str, MarketSkillRequirement],
    current: dict[str, MarketSkillRequirement],
) -> set[str]:
    return {
        skill_id
        for skill_id in previous.keys() | current.keys()
        if previous.get(skill_id) != current.get(skill_id)
    }


def _validate_replacement(
    market_skill_id: str,
    replacement: RegeneratedMarketSkill,
    requirement: MarketSkillRequirement,
    existing_skill: RoadmapSkill | None,
    phase_count: int,
    skill_ids: set[str],
) -> None:
    skill = replacement.skill
    if skill.market_skill_id != market_skill_id:
        raise ValueError(
            f"replacement for '{market_skill_id}' must use that market_skill_id"
        )
    if skill.name != requirement.name:
        raise ValueError(
            f"replacement for '{market_skill_id}' must use the current market skill name"
        )
    if existing_skill is not None and skill.skill_id != existing_skill.skill_id:
        raise ValueError(
            f"replacement for '{market_skill_id}' must preserve its roadmap skill_id"
        )
    if existing_skill is None and skill.skill_id in skill_ids:
        raise ValueError(
            f"new market skill '{market_skill_id}' duplicates roadmap skill_id "
            f"'{skill.skill_id}'"
        )
    if replacement.phase_order is None and existing_skill is None:
        raise ValueError(
            f"new market skill '{market_skill_id}' requires a phase_order"
        )
    if replacement.phase_order is not None and replacement.phase_order > phase_count:
        raise ValueError(
            f"phase_order for '{market_skill_id}' must refer to an existing phase"
        )

    resource_ids = [resource.resource_id for resource in replacement.learning_materials.resources]
    if len(resource_ids) != len(set(resource_ids)):
        raise ValueError(
            f"replacement for '{market_skill_id}' contains duplicate resource IDs"
        )
    if set(skill.resource_refs) != set(resource_ids):
        raise ValueError(
            f"resource_refs for '{market_skill_id}' must match its supplied resources"
        )
    for resource in replacement.learning_materials.resources:
        if skill.skill_id not in resource.skill_ids:
            raise ValueError(
                f"resource '{resource.resource_id}' must include roadmap skill "
                f"'{skill.skill_id}' in skill_ids"
            )

    assessment_ids = [
        assessment.assessment_id
        for assessment in replacement.learning_materials.assessments
    ]
    if len(assessment_ids) != len(set(assessment_ids)):
        raise ValueError(
            f"replacement for '{market_skill_id}' contains duplicate assessment IDs"
        )
    for practice in replacement.learning_materials.practices:
        if skill.skill_id not in practice.related_skill_ids:
            raise ValueError(
                f"practice '{practice.title}' must reference roadmap skill "
                f"'{skill.skill_id}'"
            )


def adapt_roadmap_to_market(
    context: MarketRoadmapAdaptationInput,
) -> tuple[RoadmapGenerationOutput, dict[str, SkillLearningMaterials]]:
    """Apply market changes only to affected skills and their learning materials.

    New and changed skills must have replacement content supplied by the caller.
    Removed market skills are deleted. Other skills, phases, IDs, and learning
    materials are retained. The module consumes market and generated content; it
    does not fetch market data or author resources, assessments, or practices.
    """
    roadmap = context.roadmap
    previous = _requirements_by_id(context.previous_market_context)
    current = _requirements_by_id(context.current_market_context)
    changed_ids = _changed_market_skill_ids(previous, current)
    old_skills = _skill_positions(roadmap)
    added_or_changed_ids = changed_ids & current.keys()
    removed_ids = changed_ids - current.keys()

    removed_skill_ids = {
        old_skills[market_id][1].skill_id
        for market_id in removed_ids
        if market_id in old_skills
    }
    market_id_by_skill_id = {
        skill.skill_id: market_id for market_id, (_, skill) in old_skills.items()
    }
    touched_skill_ids = removed_skill_ids | {
        old_skills[market_id][1].skill_id
        for market_id in added_or_changed_ids
        if market_id in old_skills
    }
    touched_skill_ids.update(
        context.regenerated_skills_by_market_id[market_id].skill.skill_id
        for market_id in added_or_changed_ids
        if market_id in context.regenerated_skills_by_market_id
    )
    supplemental_ids: set[str] = set()

    while True:
        newly_touched: set[str] = set()
        for phase in roadmap.phases:
            for skill in phase.skills:
                if set(skill.prerequisites) & removed_skill_ids:
                    newly_touched.add(skill.skill_id)
            for task in phase.portfolio_tasks:
                related = set(task.related_skill_ids)
                if related & touched_skill_ids:
                    newly_touched.update(related - touched_skill_ids)
        newly_touched -= touched_skill_ids
        if not newly_touched:
            break
        for skill_id in newly_touched:
            market_id = market_id_by_skill_id.get(skill_id)
            if market_id is None or market_id not in current:
                raise ValueError(
                    f"affected skill '{skill_id}' has no current market requirement "
                    "to regenerate"
                )
            if market_id not in added_or_changed_ids:
                supplemental_ids.add(market_id)
        touched_skill_ids.update(newly_touched)

    required_regeneration_ids = added_or_changed_ids | supplemental_ids
    supplied_ids = set(context.regenerated_skills_by_market_id)
    if supplied_ids != required_regeneration_ids:
        missing = sorted(required_regeneration_ids - supplied_ids)
        unexpected = sorted(supplied_ids - required_regeneration_ids)
        details = []
        if missing:
            details.append(f"missing replacement content for {missing}")
        if unexpected:
            details.append(f"unexpected replacement content for {unexpected}")
        raise ValueError("; ".join(details))

    phase_count = len(roadmap.phases)
    all_skill_ids = {
        skill.skill_id
        for phase in roadmap.phases
        for skill in phase.skills
    }
    for market_skill_id in sorted(required_regeneration_ids):
        requirement = current[market_skill_id]
        existing = old_skills.get(market_skill_id)
        replacement = context.regenerated_skills_by_market_id[market_skill_id]
        _validate_replacement(
            market_skill_id,
            replacement,
            requirement,
            existing[1] if existing else None,
            phase_count,
            all_skill_ids,
        )

    replacements = context.regenerated_skills_by_market_id

    updated_phases = []
    for phase in roadmap.phases:
        phase_data = phase.model_dump(mode="python")
        phase_skills = []
        phase_tasks = []
        for skill in phase.skills:
            market_id = _market_skill_id(skill)
            if market_id in removed_ids:
                continue
            if market_id in replacements:
                replacement = replacements[market_id]
                target_order = replacement.phase_order or phase.order
                if target_order != phase.order:
                    continue
                phase_skills.append(replacement.skill.model_dump(mode="python"))
            else:
                phase_skills.append(skill.model_dump(mode="python"))

        for task in phase.portfolio_tasks:
            if not (set(task.related_skill_ids) & touched_skill_ids):
                phase_tasks.append(task.model_dump(mode="python"))

        for market_id, replacement in replacements.items():
            target_order = replacement.phase_order or old_skills[market_id][0]
            if market_id not in old_skills and target_order == phase.order:
                phase_skills.append(replacement.skill.model_dump(mode="python"))
            if target_order == phase.order:
                phase_tasks.extend(
                    task.model_dump(mode="python")
                    for task in replacement.learning_materials.practices
                )

        if phase_skills:
            phase_data["skills"] = phase_skills
            phase_data["portfolio_tasks"] = phase_tasks
            updated_phases.append(phase_data)

    if not updated_phases:
        raise ValueError("market adaptation cannot leave the roadmap without a phase")

    skill_phase_orders = {
        skill["skill_id"]: order
        for order, phase_data in enumerate(updated_phases, start=1)
        for skill in phase_data["skills"]
    }
    roadmap_skill_ids = set(skill_phase_orders)
    for order, phase_data in enumerate(updated_phases, start=1):
        phase_data["order"] = order
        for skill in phase_data["skills"]:
            unknown = set(skill["prerequisites"]) - roadmap_skill_ids
            if unknown:
                raise ValueError(
                    f"market adaptation leaves unknown prerequisite IDs: {sorted(unknown)}"
                )
            later = [
                prerequisite
                for prerequisite in skill["prerequisites"]
                if skill_phase_orders[prerequisite] >= order
            ]
            if later:
                raise ValueError(
                    f"market adaptation places prerequisite(s) {sorted(later)} "
                    f"at or after dependent skill '{skill['skill_id']}'"
                )
        for task in phase_data["portfolio_tasks"]:
            unknown = set(task["related_skill_ids"]) - roadmap_skill_ids
            if unknown:
                raise ValueError(
                    f"market adaptation leaves portfolio task "
                    f"'{task['title']}' with unknown skill IDs: {sorted(unknown)}"
                )

    materials = dict(context.learning_materials_by_skill_id)
    for market_id in removed_ids:
        materials.pop(market_id, None)
    for market_id, replacement in replacements.items():
        materials[market_id] = replacement.learning_materials

    market_changed = (
        context.previous_market_context != context.current_market_context
    )
    if not market_changed:
        return roadmap, materials

    roadmap_data = roadmap.model_dump(mode="python")
    roadmap_data["phases"] = updated_phases
    roadmap_data["market_snapshot_id"] = context.current_market_context.snapshot_id
    roadmap_data["version"] = roadmap.version + 1
    roadmap_data["based_on_version"] = roadmap.version
    roadmap_data["generated_at"] = datetime.now(UTC)

    changes = []
    for market_id in sorted(added_or_changed_ids):
        changes.append(f"updated {current[market_id].name}")
    for market_id in sorted(removed_ids):
        changes.append(f"removed {previous[market_id].name}")
    for market_id in sorted(supplemental_ids):
        changes.append(f"refreshed {current[market_id].name}")
    roadmap_data["change_summary"] = (
        "Market requirements changed: " + ", ".join(changes)
        if changes
        else "Market snapshot refreshed; no skill requirements changed."
    )

    adapted = RoadmapGenerationOutput.model_validate(roadmap_data)
    if adapted.roadmap_id != roadmap.roadmap_id:
        raise RuntimeError("Market adaptation changed the roadmap ID")
    return adapted, materials
