"""Integration tests for roadmap generation and competency adaptation."""

from __future__ import annotations

import importlib
import json
import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from unittest.mock import MagicMock

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.roadmap.schemas import (
    RoadmapGenerationOutput,
    RoadmapGenerationInput,
    SkillLevel,
)


module1 = importlib.import_module("features.module1_f1")
MODULE3_PATH = Path(__file__).resolve().parents[1] / "features" / "module1_f3.py"
SPEC = spec_from_file_location("module1_f3", MODULE3_PATH)
assert SPEC is not None
assert SPEC.loader is not None
module3 = module_from_spec(SPEC)
SPEC.loader.exec_module(module3)


def _module3_study_data() -> tuple[int, dict[str, SkillLevel], dict[str, list[str]]]:
    """Represent validated user constraints returned by Module 3."""
    study_minutes_per_day = 60
    competency = {"sql": SkillLevel.BEGINNER}
    learning_steps = {
        "sql": [
            "Review SELECT and filtering",
            "Complete a joins exercise",
            "Build an SQL aggregation project",
        ]
    }
    return study_minutes_per_day, competency, learning_steps


def _valid_generation_response() -> str:
    return json.dumps(
        {
            "career_goal_title": "Data Analyst",
            "phases": [
                {
                    "order": 1,
                    "title": "SQL Foundations",
                    "skills": [
                        {
                            "skill_id": "sql",
                            "name": "SQL",
                            "topics": ["Existing SQL introduction"],
                            "prerequisites": [],
                            "market_skill_id": None,
                            "resource_refs": [],
                        }
                    ],
                    "estimated_duration_days": 20,
                    "portfolio_tasks": [],
                }
            ],
        }
    )


def _valid_ml_generation_response() -> str:
    return json.dumps(
        {
            "career_goal_title": "Machine Learning Engineer",
            "phases": [
                {
                    "order": 1,
                    "title": "Python Foundations",
                    "skills": [
                        {
                            "skill_id": "python",
                            "name": "Python",
                            "topics": ["Python syntax", "Functions", "Data structures"],
                            "prerequisites": [],
                            "market_skill_id": None,
                            "resource_refs": [],
                        }
                    ],
                    "estimated_duration_days": 20,
                    "portfolio_tasks": [],
                },
                {
                    "order": 2,
                    "title": "Data and Numerical Computing",
                    "skills": [
                        {
                            "skill_id": "numpy",
                            "name": "NumPy",
                            "topics": ["Arrays", "Vectorization", "Broadcasting"],
                            "prerequisites": ["python"],
                            "market_skill_id": None,
                            "resource_refs": [],
                        }
                    ],
                    "estimated_duration_days": 25,
                    "portfolio_tasks": [],
                },
                {
                    "order": 3,
                    "title": "Data Analysis with Pandas",
                    "skills": [
                        {
                            "skill_id": "pandas",
                            "name": "Pandas",
                            "topics": ["DataFrames", "Cleaning", "Grouping"],
                            "prerequisites": ["python", "numpy"],
                            "market_skill_id": None,
                            "resource_refs": [],
                        }
                    ],
                    "estimated_duration_days": 25,
                    "portfolio_tasks": [],
                },
                {
                    "order": 4,
                    "title": "Machine Learning Fundamentals",
                    "skills": [
                        {
                            "skill_id": "scikit-learn",
                            "name": "Scikit-learn",
                            "topics": ["Regression", "Classification", "Model evaluation"],
                            "prerequisites": ["numpy", "pandas"],
                            "market_skill_id": None,
                            "resource_refs": [],
                        }
                    ],
                    "estimated_duration_days": 30,
                    "portfolio_tasks": [],
                },
            ],
        }
    )


def test_module1_accepts_module3_study_and_competency_constraints() -> None:
    study_minutes_per_day, competency_by_skill, _ = _module3_study_data()
    generation_input = RoadmapGenerationInput(
        career_goal="Data Analyst",
        current_skills=["SQL"],
        current_skill_level=competency_by_skill["sql"],
        available_study_minutes_per_day=study_minutes_per_day,
    )

    response = MagicMock()
    response.choices = [
        MagicMock(message=MagicMock(content=_valid_generation_response()))
    ]
    generator = module1.PersonalizedRoadmapGenerator(api_key="fake-key")
    generator.client.chat.completions.create = MagicMock(return_value=response)
    roadmap = generator.generate(generation_input)

    assert isinstance(roadmap, RoadmapGenerationOutput)
    assert generation_input.available_study_minutes_per_day == 60


def test_module3_adapts_module1_generated_roadmap() -> None:
    study_minutes_per_day, competency_by_skill, learning_steps = _module3_study_data()
    generation_input = RoadmapGenerationInput(
        career_goal="Data Analyst",
        current_skills=["SQL"],
        current_skill_level=competency_by_skill["sql"],
        available_study_minutes_per_day=study_minutes_per_day,
    )
    roadmap = module1.PersonalizedRoadmapGenerator(api_key="fake-key")._parse_response(
        _valid_generation_response(), generation_input
    )

    context = module3.CompetencyAdaptationInput(
        roadmap=roadmap,
        competency_by_skill=competency_by_skill,
        required_competency_by_skill={"sql": SkillLevel.ADVANCED},
        learning_steps_by_skill={
            "sql": {
                SkillLevel.BEGINNER: learning_steps["sql"][:1],
                SkillLevel.INTERMEDIATE: learning_steps["sql"][:2],
                SkillLevel.ADVANCED: learning_steps["sql"],
            }
        },
    )
    adapted = module3.adapt_roadmap_to_competency(context)

    assert adapted.version == roadmap.version + 1
    assert adapted.based_on_version == roadmap.version
    assert adapted.phases[0].skills[0].topics == learning_steps["sql"]
    assert adapted.phases[0].skills[0].skill_id == "sql"


def _run_dummy_user_flow() -> RoadmapGenerationOutput:
    """Tune this scenario locally with representative Module 3 dummy data."""
    generation_input = RoadmapGenerationInput(
        career_goal="Machine Learning Engineer",
        current_skills=["Basic Python"],
        current_skill_level=SkillLevel.BEGINNER,
        available_study_minutes_per_day=45,
    )
    response = MagicMock()
    response.choices = [
        MagicMock(message=MagicMock(content=_valid_ml_generation_response()))
    ]
    generator = module1.PersonalizedRoadmapGenerator(api_key="fake-key")
    generator.client.chat.completions.create = MagicMock(return_value=response)
    roadmap = generator.generate(generation_input)

    context = module3.CompetencyAdaptationInput(
        roadmap=roadmap,
        competency_by_skill={"python": SkillLevel.BEGINNER},
        required_competency_by_skill={"python": SkillLevel.INTERMEDIATE},
        learning_steps_by_skill={
            "python": {
                SkillLevel.BEGINNER: ["Python data structures", "NumPy arrays"],
                SkillLevel.INTERMEDIATE: ["Pandas preprocessing", "Training loops in Python"],
            }
        },
        completed_steps_by_skill={"python": []},
    )
    adapted = module3.adapt_roadmap_to_competency(context)

    return adapted


def test_dummy_user_flow_produces_adapted_ml_roadmap(capsys) -> None:
    adapted = _run_dummy_user_flow()
    print(json.dumps(adapted.model_dump(mode="json"), indent=2))
    output = capsys.readouterr().out
    assert "Python data structures" in output
    assert adapted.phases[0].skills[0].topics == [
        "Python data structures",
        "NumPy arrays",
        "Pandas preprocessing",
        "Training loops in Python",
    ]


if __name__ == "__main__":
    print(json.dumps(_run_dummy_user_flow().model_dump(mode="json"), indent=2))
