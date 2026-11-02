from datetime import UTC, datetime
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.roadmap.schemas import (
    RoadmapGenerationOutput,
    SkillLevel,
)


MODULE_PATH = Path(__file__).resolve().parents[1] / "features" / "module1-f3.py"
SPEC = spec_from_file_location("competency_adaptation", MODULE_PATH)
assert SPEC is not None
assert SPEC.loader is not None
MODULE = module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

CompetencyAdaptationInput = MODULE.CompetencyAdaptationInput
adapt_roadmap_to_competency = MODULE.adapt_roadmap_to_competency


def sample_roadmap() -> RoadmapGenerationOutput:
    return RoadmapGenerationOutput.model_validate(
        {
            "roadmap_id": "00000000-0000-0000-0000-000000000001",
            "version": 2,
            "based_on_version": 1,
            "career_goal_title": "Data Analyst",
            "phases": [
                {
                    "phase_id": "00000000-0000-0000-0000-000000000002",
                    "order": 1,
                    "title": "SQL",
                    "skills": [
                        {
                            "skill_id": "sql",
                            "name": "SQL",
                            "market_skill_id": "sql",
                            "topics": ["Existing introduction", "Existing joins"],
                        }
                    ],
                    "estimated_duration_days": 14,
                }
            ],
            "generated_at": datetime(2026, 10, 30, tzinfo=UTC),
        }
    )


def context_for(
    competency: SkillLevel | None,
    required: SkillLevel = SkillLevel.ADVANCED,
    completed: list[str] | None = None,
) -> CompetencyAdaptationInput:
    return CompetencyAdaptationInput(
        roadmap=sample_roadmap(),
        competency_by_skill={"sql": competency},
        required_competency_by_skill={"sql": required},
        learning_steps_by_skill={
            "sql": {
                SkillLevel.BEGINNER: ["Foundational SELECT queries"],
                SkillLevel.INTERMEDIATE: ["Window functions"],
                SkillLevel.ADVANCED: ["Query optimization"],
            }
        },
        completed_steps_by_skill={"sql": completed or []},
    )


@pytest.mark.parametrize(
    ("competency", "expected_steps"),
    [
        (
            SkillLevel.BEGINNER,
            [
                "Foundational SELECT queries",
                "Window functions",
                "Query optimization",
            ],
        ),
        (
            SkillLevel.INTERMEDIATE,
            ["Window functions", "Query optimization"],
        ),
        (SkillLevel.ADVANCED, ["Query optimization"]),
    ],
)
def test_uses_steps_for_current_competency(
    competency: SkillLevel,
    expected_steps: list[str],
) -> None:
    adapted = adapt_roadmap_to_competency(context_for(competency))

    assert adapted.phases[0].skills[0].topics == expected_steps
    assert isinstance(adapted, RoadmapGenerationOutput)
    assert adapted.version == 3
    assert adapted.based_on_version == 2


def test_competency_above_requirement_preserves_existing_roadmap() -> None:
    roadmap = sample_roadmap()
    adapted = adapt_roadmap_to_competency(
        context_for(SkillLevel.ADVANCED, required=SkillLevel.INTERMEDIATE)
    )

    assert adapted.phases[0].skills[0].topics == roadmap.phases[0].skills[0].topics
    assert adapted.version == roadmap.version
    assert adapted.based_on_version == roadmap.based_on_version


def test_equal_competency_and_requirement_uses_only_that_level() -> None:
    adapted = adapt_roadmap_to_competency(
        context_for(SkillLevel.INTERMEDIATE, required=SkillLevel.INTERMEDIATE)
    )

    assert adapted.phases[0].skills[0].topics == ["Window functions"]


def test_missing_required_learning_tier_preserves_existing_topics() -> None:
    context = context_for(SkillLevel.BEGINNER)
    context.learning_steps_by_skill = {
        "sql": {
            SkillLevel.BEGINNER: ["Foundational SELECT queries"],
            SkillLevel.ADVANCED: ["Query optimization"],
        }
    }

    adapted = adapt_roadmap_to_competency(context)

    assert adapted.phases[0].skills[0].topics == [
        "Existing introduction",
        "Existing joins",
    ]
    assert adapted.version == 2


def test_missing_required_competency_preserves_existing_topics() -> None:
    context = CompetencyAdaptationInput(
        roadmap=sample_roadmap(),
        competency_by_skill={"sql": SkillLevel.BEGINNER},
        learning_steps_by_skill={
            "sql": {SkillLevel.BEGINNER: ["Foundational SELECT queries"]}
        },
    )

    adapted = adapt_roadmap_to_competency(context)

    assert adapted.phases[0].skills[0].topics == [
        "Existing introduction",
        "Existing joins",
    ]


def test_completed_steps_and_roadmap_identifiers_are_preserved() -> None:
    original = sample_roadmap()
    completed_progress = {"sql": ["Existing joins"]}
    context = context_for(SkillLevel.ADVANCED, completed=completed_progress["sql"])
    adapted = adapt_roadmap_to_competency(
        context
    )

    assert "Existing joins" in adapted.phases[0].skills[0].topics
    assert "Query optimization" in adapted.phases[0].skills[0].topics
    assert completed_progress == {"sql": ["Existing joins"]}
    assert adapted.roadmap_id == original.roadmap_id
    assert adapted.phases[0].phase_id == original.phases[0].phase_id
    assert adapted.phases[0].skills[0].market_skill_id == "sql"
    assert adapted.assessment_evidence_ids == original.assessment_evidence_ids
    assert adapted.market_snapshot_id == original.market_snapshot_id


def test_missing_competency_preserves_existing_roadmap_without_new_version() -> None:
    adapted = adapt_roadmap_to_competency(context_for(None))

    assert adapted.phases[0].skills[0].topics == [
        "Existing introduction",
        "Existing joins",
    ]
    assert adapted.version == 2
    assert adapted.based_on_version == 1


def test_missing_learning_steps_preserves_existing_roadmap() -> None:
    context = context_for(SkillLevel.BEGINNER)
    context.learning_steps_by_skill = {}

    adapted = adapt_roadmap_to_competency(context)

    assert adapted.phases[0].skills[0].topics == [
        "Existing introduction",
        "Existing joins",
    ]
    assert adapted.version == 2


def test_invalid_competency_and_blank_step_data_are_rejected() -> None:
    with pytest.raises(ValidationError):
        CompetencyAdaptationInput(
            roadmap=sample_roadmap(),
            competency_by_skill={"sql": "expert"},
        )

    with pytest.raises(ValidationError, match="learning steps must not be blank"):
        CompetencyAdaptationInput(
            roadmap=sample_roadmap(),
            learning_steps_by_skill={"sql": {SkillLevel.BEGINNER: [" "]}},
        )


def test_context_accepts_schema_values_from_string_keys() -> None:
    context = CompetencyAdaptationInput.model_validate(
        {
            "roadmap": sample_roadmap().model_dump(mode="json"),
            "competency_by_skill": {"sql": "beginner"},
            "required_competency_by_skill": {"sql": "advanced"},
            "learning_steps_by_skill": {
            "sql": {
                "beginner": ["Foundational SELECT queries"],
                "intermediate": ["Window functions"],
                "advanced": ["Query optimization"],
            }
            },
        }
    )

    adapted = adapt_roadmap_to_competency(context)

    assert adapted.phases[0].skills[0].topics == [
        "Foundational SELECT queries",
        "Window functions",
        "Query optimization",
    ]


def test_completed_topic_text_is_not_duplicated_in_selected_steps() -> None:
    context = context_for(
        SkillLevel.BEGINNER,
        completed=["Foundational SELECT queries"],
    )

    adapted = adapt_roadmap_to_competency(context)

    assert adapted.phases[0].skills[0].topics.count(
        "Foundational SELECT queries"
    ) == 1
    assert adapted.phases[0].skills[0].topics[0] == "Foundational SELECT queries"


def test_completed_step_not_already_in_roadmap_is_still_preserved() -> None:
    adapted = adapt_roadmap_to_competency(
        context_for(SkillLevel.INTERMEDIATE, completed=["Completed external step"])
    )

    assert adapted.phases[0].skills[0].topics == [
        "Completed external step",
        "Window functions",
        "Query optimization",
    ]


def test_output_keeps_phase_uuid_type() -> None:
    adapted = adapt_roadmap_to_competency(context_for(SkillLevel.ADVANCED))

    assert isinstance(adapted.phases[0].phase_id, UUID)
