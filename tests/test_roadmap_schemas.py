from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.roadmap.schemas import (
    MarketContext,
    MarketSkillRequirement,
    RoadmapGenerationInput,
    RoadmapGenerationOutput,
    RoadmapPhase,
    RoadmapSkill,
    SkillLevel,
)


def valid_input() -> dict[str, object]:
    return {
        "career_goal": "  data   analyst ",
        "current_skills": [" Excel ", "SQL"],
        "current_skill_level": "beginner",
        "available_study_minutes_per_day": 60,
    }


def test_valid_input_is_normalized_and_accepts_future_market_context() -> None:
    payload = valid_input()
    payload["market_context"] = {
        "snapshot_id": "market-2026-10",
        "target_role": "Data Analyst",
        "required_skills": [
            {
                "skill_id": "sql",
                "name": "SQL",
                "required_level": "intermediate",
            }
        ],
    }

    request = RoadmapGenerationInput.model_validate(payload)

    assert request.career_goal == "data analyst"
    assert request.current_skills == ["Excel", "SQL"]
    assert request.available_study_minutes_per_day == 60
    assert request.market_context is not None
    assert request.market_context.snapshot_id == "market-2026-10"


@pytest.mark.parametrize(
    ("updates", "field"),
    [
        ({"career_goal": "   "}, "career_goal"),
        ({"current_skill_level": "expert"}, "current_skill_level"),
        ({"available_study_minutes_per_day": 0}, "available_study_minutes_per_day"),
        ({"available_study_minutes_per_day": 1441}, "available_study_minutes_per_day"),
        ({"current_skills": ["SQL", " sql "]}, "current_skills"),
        ({"unexpected": "value"}, "unexpected"),
    ],
)
def test_invalid_input_is_rejected(updates: dict[str, object], field: str) -> None:
    payload = valid_input()
    payload.update(updates)

    with pytest.raises(ValidationError) as exc_info:
        RoadmapGenerationInput.model_validate(payload)

    assert field in str(exc_info.value)


def test_valid_output_preserves_market_and_update_provenance() -> None:
    output = RoadmapGenerationOutput.model_validate(
        {
            "version": 2,
            "based_on_version": 1,
            "career_goal_title": "  Data   Analyst ",
            "phases": [
                {
                    "order": 1,
                    "title": "Foundations",
                    "skills": [
                        {
                            "skill_id": "sql",
                            "name": "SQL",
                            "topics": [" SELECT ", " joins "],
                            "prerequisites": [],
                            "market_skill_id": "sql",
                            "resource_refs": ["resource-123"],
                        }
                    ],
                    "estimated_duration_days": 14,
                    "portfolio_tasks": [
                        {
                            "title": "Query a public dataset",
                            "description": "Build a small analysis and explain the results.",
                            "related_skill_ids": ["sql"],
                        }
                    ],
                }
            ],
            "market_snapshot_id": "market-2026-10",
            "assessment_evidence_ids": ["assessment-123"],
            "generated_at": datetime.now(UTC).isoformat(),
            "change_summary": "Updated SQL practice based on new requirements.",
        }
    )

    assert output.version == 2
    assert output.based_on_version == 1
    assert output.career_goal_title == "Data Analyst"
    assert output.phases[0].skills[0].topics == ["SELECT", "joins"]
    assert output.phases[0].portfolio_tasks[0].related_skill_ids == ["sql"]
    assert output.market_snapshot_id == "market-2026-10"


def test_output_rejects_nonconsecutive_phase_order() -> None:
    phase = RoadmapPhase(
        order=2,
        title="Core skills",
        skills=[RoadmapSkill(skill_id="sql", name="SQL", topics=["joins"])],
        estimated_duration_days=14,
    )

    with pytest.raises(ValidationError, match="ordered consecutively"):
        RoadmapGenerationOutput(
            career_goal_title="Data Analyst",
            phases=[phase],
            generated_at=datetime.now(UTC),
        )


def test_market_context_rejects_empty_requirements() -> None:
    with pytest.raises(ValidationError):
        MarketContext(snapshot_id="market-1", required_skills=[])


def test_skill_level_enum_matches_input_contract() -> None:
    assert SkillLevel.BEGINNER.value == "beginner"
    assert SkillLevel.INTERMEDIATE.value == "intermediate"
    assert SkillLevel.ADVANCED.value == "advanced"
