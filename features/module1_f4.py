"""Adapt roadmap phase estimates to a learner's daily study-time budget."""

from datetime import UTC, datetime
from math import ceil

from pydantic import BaseModel, ConfigDict, Field

from app.roadmap.schemas import RoadmapGenerationOutput


class StudyTimeAdaptationInput(BaseModel):
    """Module-local context; shared roadmap schemas remain unchanged."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    roadmap: RoadmapGenerationOutput
    previous_available_study_minutes_per_day: int = Field(gt=0, le=1440)
    available_study_minutes_per_day: int = Field(gt=0, le=1440)


def adapt_roadmap_to_study_time(
    context: StudyTimeAdaptationInput,
) -> RoadmapGenerationOutput:
    """Scale phase durations to the new daily study-time budget.

    Existing phase estimates are treated as estimates for the previously
    available daily minutes. Topic order and roadmap content are unchanged.
    """
    roadmap = context.roadmap
    previous_minutes = context.previous_available_study_minutes_per_day
    available_minutes = context.available_study_minutes_per_day

    if previous_minutes == available_minutes:
        return roadmap

    roadmap_data = roadmap.model_dump(mode="python")
    updated_phases = []
    changed = False

    for phase in roadmap.phases:
        phase_data = phase.model_dump(mode="python")
        adapted_days = max(
            1,
            ceil(
                phase.estimated_duration_days
                * previous_minutes
                / available_minutes
            ),
        )
        if adapted_days != phase.estimated_duration_days:
            changed = True
            phase_data["estimated_duration_days"] = adapted_days
        updated_phases.append(phase_data)

    if not changed:
        return roadmap

    roadmap_id = roadmap.roadmap_id
    phase_ids = [phase.phase_id for phase in roadmap.phases]
    roadmap_data["phases"] = updated_phases
    roadmap_data["version"] = roadmap.version + 1
    roadmap_data["based_on_version"] = roadmap.version
    roadmap_data["generated_at"] = datetime.now(UTC)
    roadmap_data["change_summary"] = (
        "Phase duration estimates adapted to the learner's daily study-time "
        f"availability ({available_minutes} minutes per day)."
    )

    adapted = RoadmapGenerationOutput.model_validate(roadmap_data)
    if adapted.roadmap_id != roadmap_id:
        raise RuntimeError("Study-time adaptation changed the roadmap ID")
    if [phase.phase_id for phase in adapted.phases] != phase_ids:
        raise RuntimeError("Study-time adaptation changed a phase ID")
    return adapted
