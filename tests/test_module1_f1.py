"""Tests for features/module1-f1 — Personalized Roadmap Generator."""

from __future__ import annotations

import importlib
import json
from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

import pytest

from app.roadmap.schemas import (
    RoadmapGenerationInput,
    RoadmapGenerationOutput,
    SkillLevel,
)

# Import the underscore-delimited Python module.
mod = importlib.import_module("features.module1_f1")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _sample_input() -> RoadmapGenerationInput:
    return RoadmapGenerationInput(
        career_goal="Data Analyst",
        current_skills=["Excel", "SQL"],
        current_skill_level=SkillLevel.BEGINNER,
        available_study_minutes_per_day=60,
    )


def _valid_llm_json() -> str:
    """Return the kind of JSON the LLM should produce."""
    return json.dumps({
        "career_goal_title": "Data Analyst",
        "phases": [
            {
                "order": 1,
                "title": "Foundations",
                "skills": [
                    {
                        "skill_id": "python-basics",
                        "name": "Python Basics",
                        "topics": ["Variables", "Control flow", "Functions"],
                        "prerequisites": [],
                        "resource_refs": [],
                    }
                ],
                "estimated_duration_days": 21,
                "portfolio_tasks": [
                    {
                        "title": "Build a CLI calculator",
                        "description": "Create a command-line calculator to practice Python basics.",
                        "related_skill_ids": ["python-basics"],
                    }
                ],
            },
            {
                "order": 2,
                "title": "Data Wrangling",
                "skills": [
                    {
                        "skill_id": "pandas",
                        "name": "Pandas",
                        "topics": ["DataFrames", "Cleaning", "Aggregation"],
                        "prerequisites": ["python-basics"],
                        "resource_refs": [],
                    }
                ],
                "estimated_duration_days": 28,
                "portfolio_tasks": [
                    {
                        "title": "Clean a public dataset",
                        "description": "Download a messy CSV and produce a clean version with documentation.",
                        "related_skill_ids": ["pandas"],
                    }
                ],
            },
            {
                "order": 3,
                "title": "Visualization and Reporting",
                "skills": [
                    {
                        "skill_id": "matplotlib",
                        "name": "Matplotlib",
                        "topics": ["Line charts", "Bar charts", "Customisation"],
                        "prerequisites": ["pandas"],
                        "resource_refs": [],
                    }
                ],
                "estimated_duration_days": 14,
                "portfolio_tasks": [
                    {
                        "title": "Dashboard prototype",
                        "description": "Create a static dashboard from the cleaned dataset.",
                        "related_skill_ids": ["matplotlib"],
                    }
                ],
            },
        ],
    })


# ---------------------------------------------------------------------------
# Unit tests (LLM is mocked)
# ---------------------------------------------------------------------------

class TestBuildPrompts:
    def test_user_prompt_includes_all_input_fields(self) -> None:
        prompt = mod.PersonalizedRoadmapGenerator._build_user_prompt(_sample_input())
        assert "Data Analyst" in prompt
        assert "Excel" in prompt
        assert "SQL" in prompt
        assert "beginner" in prompt
        assert "60" in prompt

    def test_system_prompt_uses_output_schema(self) -> None:
        prompt = mod.PersonalizedRoadmapGenerator._build_system_prompt()
        assert "roadmap_id" in prompt
        assert "skill_id" in prompt
        assert "related_skill_ids" in prompt


class TestParseResponse:
    def test_plain_json(self) -> None:
        output = mod.PersonalizedRoadmapGenerator._parse_response(
            _valid_llm_json(), _sample_input()
        )
        assert isinstance(output, RoadmapGenerationOutput)
        assert output.career_goal_title == "Data Analyst"
        assert output.phases[1].skills[0].prerequisites == ["python-basics"]

    def test_markdown_fenced_json(self) -> None:
        fenced = f"```json\n{_valid_llm_json()}\n```"
        output = mod.PersonalizedRoadmapGenerator._parse_response(
            fenced, _sample_input()
        )
        assert isinstance(output, RoadmapGenerationOutput)

    def test_bad_json_raises(self) -> None:
        with pytest.raises(ValueError, match="invalid JSON"):
            mod.PersonalizedRoadmapGenerator._parse_response(
                "not json at all", _sample_input()
            )


class TestGenerateRoadmap:
    def test_returns_valid_output_on_good_llm_response(self) -> None:
        response = MagicMock()
        response.choices = [MagicMock(message=MagicMock(content=_valid_llm_json()))]
        generator = mod.PersonalizedRoadmapGenerator(api_key="fake-key")
        generator.client.chat.completions.create = MagicMock(return_value=response)

        result = generator.generate(_sample_input())

        assert isinstance(result, RoadmapGenerationOutput)
        assert result.career_goal_title == "Data Analyst"
        assert len(result.phases) == 3
        assert result.phases[0].order == 1
        assert result.phases[1].skills[0].prerequisites == ["python-basics"]

    def test_raises_on_missing_api_key(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("GROQ_API_KEY", raising=False)
        with pytest.raises(ValueError, match="GROQ_API_KEY"):
            mod.PersonalizedRoadmapGenerator()

    def test_retries_on_bad_json_then_succeeds(self) -> None:
        bad_response = MagicMock()
        bad_response.choices = [MagicMock(message=MagicMock(content="NOT JSON"))]
        good_response = MagicMock()
        good_response.choices = [MagicMock(message=MagicMock(content=_valid_llm_json()))]
        generator = mod.PersonalizedRoadmapGenerator(api_key="fake-key")
        generator.client.chat.completions.create = MagicMock(
            side_effect=[bad_response, good_response]
        )

        result = generator.generate(_sample_input())
        assert isinstance(result, RoadmapGenerationOutput)

    def test_raises_after_exhausting_retries(self) -> None:
        bad_response = MagicMock()
        bad_response.choices = [MagicMock(message=MagicMock(content="NOT JSON"))]
        generator = mod.PersonalizedRoadmapGenerator(api_key="fake-key")
        generator.client.chat.completions.create = MagicMock(return_value=bad_response)

        with pytest.raises(ValueError, match="Groq returned invalid JSON"):
            generator.generate(_sample_input())
