from datetime import UTC, datetime
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.roadmap.schemas import RoadmapGenerationOutput, SkillLevel


MODULE_PATH = Path(__file__).resolve().parents[1] / "features" / "module1_f4.py"
SPEC = spec_from_file_location("study_time_adaptation", MODULE_PATH)
assert SPEC is not None
assert SPEC.loader is not None
MODULE = module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

StudyTimeAdaptationInput = MODULE.StudyTimeAdaptationInput
adapt_roadmap_to_study_time = MODULE.adapt_roadmap_to_study_time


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
                    "title": "SQL Foundations",
                    "skills": [
                        {
                            "skill_id": "sql",
                            "name": "SQL",
                            "market_skill_id": "sql",
                            "topics": ["SELECT", "Joins"],
                            "prerequisites": [],
                            "resource_refs": ["sql-guide"],
                        }
                    ],
                    "estimated_duration_days": 20,
                    "portfolio_tasks": [
                        {
                            "title": "Analyze a dataset",
                            "description": "Use SQL to answer questions about data.",
                            "related_skill_ids": ["sql"],
                        }
                    ],
                },
                {
                    "phase_id": "00000000-0000-0000-0000-000000000003",
                    "order": 2,
                    "title": "Advanced SQL",
                    "skills": [
                        {
                            "skill_id": "sql-advanced",
                            "name": "Advanced SQL",
                            "topics": ["Window functions"],
                            "prerequisites": ["sql"],
                        }
                    ],
                    "estimated_duration_days": 1,
                    "portfolio_tasks": [],
                },
            ],
            "market_snapshot_id": "market-2026-10",
            "assessment_evidence_ids": ["assessment-1"],
            "generated_at": datetime(2026, 10, 30, tzinfo=UTC),
            "change_summary": "Original plan.",
        }
    )


def context_for(
    previous_minutes: int = 60,
    available_minutes: int = 120,
) -> StudyTimeAdaptationInput:
    return StudyTimeAdaptationInput(
        roadmap=sample_roadmap(),
        previous_available_study_minutes_per_day=previous_minutes,
        available_study_minutes_per_day=available_minutes,
    )


@pytest.mark.parametrize(
    ("previous_minutes", "available_minutes", "expected_days"),
    [
        (60, 120, [10, 1]),
        (60, 30, [40, 2]),
        (60, 40, [30, 2]),
        (60, 1440, [1, 1]),
    ],
)
def test_scales_phase_estimates_and_rounds_up(
    previous_minutes: int,
    available_minutes: int,
    expected_days: list[int],
) -> None:
    adapted = adapt_roadmap_to_study_time(
        context_for(previous_minutes, available_minutes)
    )

    assert [
        phase.estimated_duration_days for phase in adapted.phases
    ] == expected_days
    assert all(phase.estimated_duration_days >= 1 for phase in adapted.phases)
    assert adapted.version == 3
    assert adapted.based_on_version == 2
    assert "study-time availability" in adapted.change_summary


def test_preserves_roadmap_content_identifiers_and_provenance() -> None:
    original = sample_roadmap()
    adapted = adapt_roadmap_to_study_time(context_for())

    assert adapted.roadmap_id == original.roadmap_id
    assert [phase.phase_id for phase in adapted.phases] == [
        phase.phase_id for phase in original.phases
    ]
    assert all(isinstance(phase.phase_id, UUID) for phase in adapted.phases)
    assert [phase.order for phase in adapted.phases] == [1, 2]
    assert [
        [skill.model_dump() for skill in phase.skills]
        for phase in adapted.phases
    ] == [
        [skill.model_dump() for skill in phase.skills]
        for phase in original.phases
    ]
    assert [
        [task.model_dump() for task in phase.portfolio_tasks]
        for phase in adapted.phases
    ] == [
        [task.model_dump() for task in phase.portfolio_tasks]
        for phase in original.phases
    ]
    assert adapted.market_snapshot_id == original.market_snapshot_id
    assert adapted.assessment_evidence_ids == original.assessment_evidence_ids
    assert adapted.career_goal_title == original.career_goal_title


def test_equal_study_time_returns_original_without_new_version() -> None:
    context = context_for(60, 60)
    roadmap = context.roadmap

    adapted = adapt_roadmap_to_study_time(context)

    assert adapted is roadmap
    assert adapted.version == 2
    assert adapted.based_on_version == 1


def test_no_duration_change_does_not_create_new_version() -> None:
    roadmap = sample_roadmap()
    roadmap.phases[0].estimated_duration_days = 1
    roadmap.phases[1].estimated_duration_days = 1

    adapted = adapt_roadmap_to_study_time(
        StudyTimeAdaptationInput(
            roadmap=roadmap,
            previous_available_study_minutes_per_day=60,
            available_study_minutes_per_day=120,
        )
    )

    assert adapted is roadmap
    assert adapted.version == roadmap.version


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("previous_available_study_minutes_per_day", 0),
        ("previous_available_study_minutes_per_day", 1441),
        ("available_study_minutes_per_day", 0),
        ("available_study_minutes_per_day", 1441),
    ],
)
def test_rejects_study_time_outside_existing_input_limits(
    field: str,
    value: int,
) -> None:
    payload = {
        "roadmap": sample_roadmap(),
        "previous_available_study_minutes_per_day": 60,
        "available_study_minutes_per_day": 120,
    }
    payload[field] = value

    with pytest.raises(ValidationError, match=field):
        StudyTimeAdaptationInput.model_validate(payload)


def test_composes_after_competency_adaptation() -> None:
    competency_path = (
        Path(__file__).resolve().parents[1] / "features" / "module1_f3.py"
    )
    competency_spec = spec_from_file_location(
        "competency_adaptation_for_study_time_test",
        competency_path,
    )
    assert competency_spec is not None
    assert competency_spec.loader is not None
    competency_module = module_from_spec(competency_spec)
    competency_spec.loader.exec_module(competency_module)

    competency_context = competency_module.CompetencyAdaptationInput(
        roadmap=sample_roadmap(),
        competency_by_skill={"sql": SkillLevel.BEGINNER},
        required_competency_by_skill={"sql": SkillLevel.BEGINNER},
        learning_steps_by_skill={
            "sql": {SkillLevel.BEGINNER: ["Practice SQL filtering"]}
        },
    )
    competency_adapted = competency_module.adapt_roadmap_to_competency(
        competency_context
    )
    study_time_adapted = adapt_roadmap_to_study_time(
        StudyTimeAdaptationInput(
            roadmap=competency_adapted,
            previous_available_study_minutes_per_day=60,
            available_study_minutes_per_day=120,
        )
    )

    assert study_time_adapted.version == competency_adapted.version + 1
    assert study_time_adapted.based_on_version == competency_adapted.version
    assert study_time_adapted.phases[0].skills[0].topics == [
        "Practice SQL filtering"
    ]
    assert study_time_adapted.roadmap_id == competency_adapted.roadmap_id
