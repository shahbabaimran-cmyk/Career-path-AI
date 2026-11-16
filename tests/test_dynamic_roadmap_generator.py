"""Tests for the integrated dynamic roadmap generator (F1 + F3 + F4)."""

from __future__ import annotations

import importlib
import json
from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

import pytest

from app.roadmap.schemas import (
    EvidenceSource,
    LearnerCompetency,
    LearnerSkillEvidence,
    MarketContext,
    MarketSkillRequirement,
    RoadmapGenerationInput,
    RoadmapGenerationOutput,
    SkillLevel,
)

# Import the dynamic generator module (placed in tests/ per request).
mod = importlib.import_module("tests.dynamic_roadmap_generator")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _sample_market_context() -> MarketContext:
    return MarketContext(
        snapshot_id="market-2026-10",
        target_role="Data Analyst",
        required_skills=[
            MarketSkillRequirement(
                skill_id="sql",
                name="SQL",
                required_level=SkillLevel.INTERMEDIATE,
            ),
            MarketSkillRequirement(
                skill_id="python",
                name="Python",
                required_level=SkillLevel.BEGINNER,
            ),
        ],
    )


def _valid_llm_dict(career_goal: str = "Data Analyst") -> dict:
    return {
        "career_goal_title": career_goal,
        "generated_at": datetime.now(UTC).isoformat(),
        "phases": [
            {
                "order": 1,
                "title": "Python Foundations",
                "skills": [
                    {
                        "skill_id": "python",
                        "name": "Python",
                        "topics": ["Variables", "Functions", "Data structures"],
                        "prerequisites": [],
                        "market_skill_id": "python",
                        "resource_refs": [],
                    }
                ],
                "estimated_duration_days": 21,
                "portfolio_tasks": [
                    {
                        "title": "Build a CLI tool",
                        "description": "Create a command-line tool using Python.",
                        "related_skill_ids": ["python"],
                    }
                ],
            },
            {
                "order": 2,
                "title": "SQL Foundations",
                "skills": [
                    {
                        "skill_id": "sql",
                        "name": "SQL",
                        "topics": ["SELECT", "Joins", "Aggregation"],
                        "prerequisites": [],
                        "market_skill_id": "sql",
                        "resource_refs": [],
                    }
                ],
                "estimated_duration_days": 21,
                "portfolio_tasks": [
                    {
                        "title": "Query a public dataset",
                        "description": "Write SQL queries against a public dataset.",
                        "related_skill_ids": ["sql"],
                    }
                ],
            },
        ],
    }


# ---------------------------------------------------------------------------
# Module import tests
# ---------------------------------------------------------------------------

class TestModuleImports:
    def test_f1_imported(self) -> None:
        assert hasattr(mod, "PersonalizedRoadmapGenerator")
        assert hasattr(mod, "generate_personalized_roadmap")

    def test_f3_imported(self) -> None:
        assert hasattr(mod, "CompetencyAdaptationInput")
        assert hasattr(mod, "adapt_roadmap_to_competency")

    def test_f4_imported(self) -> None:
        assert hasattr(mod, "StudyTimeAdaptationInput")
        assert hasattr(mod, "adapt_roadmap_to_study_time")


# ---------------------------------------------------------------------------
# generate_dynamic_roadmap tests
# ---------------------------------------------------------------------------

class TestGenerateDynamicRoadmap:
    def test_generates_roadmap_via_f1(self) -> None:
        mock_output = RoadmapGenerationOutput.model_validate(
            _valid_llm_dict()
        )

        with patch.object(
            mod.PersonalizedRoadmapGenerator, "generate",
            return_value=mock_output,
        ) as mock_generate:
            result = mod.generate_dynamic_roadmap(
                career_goal="Data Analyst",
                available_study_minutes_per_day=60,
                current_skill_level=SkillLevel.BEGINNER,
            )

            assert isinstance(result, RoadmapGenerationOutput)
            assert result.career_goal_title == "Data Analyst"
            mock_generate.assert_called_once()

    def test_passes_market_context_to_f1(self) -> None:
        captured = {}

        def fake_generate(input_data: RoadmapGenerationInput) -> RoadmapGenerationOutput:
            captured["input"] = input_data
            return RoadmapGenerationOutput.model_validate(
                _valid_llm_dict(input_data.career_goal)
            )

        with patch.object(
            mod.PersonalizedRoadmapGenerator, "generate", side_effect=fake_generate
        ):
            mod.generate_dynamic_roadmap(
                career_goal="Data Analyst",
                available_study_minutes_per_day=60,
                current_skill_level=SkillLevel.BEGINNER,
                market_context=_sample_market_context(),
            )

        assert captured["input"].market_context is not None
        assert captured["input"].market_context.snapshot_id == "market-2026-10"

    def test_applies_f3_when_competency_supplied(self) -> None:
        roadmap = RoadmapGenerationOutput.model_validate(
            _valid_llm_dict()
        )

        with patch.object(
            mod.PersonalizedRoadmapGenerator, "generate", return_value=roadmap
        ), patch.object(
            mod, "adapt_roadmap_to_competency", return_value=roadmap
        ) as mock_f3, patch.object(
            mod, "adapt_roadmap_to_study_time", side_effect=lambda ctx: ctx.roadmap
        ):
            competency = LearnerCompetency(
                skills=[
                    LearnerSkillEvidence(
                        skill_id="python",
                        skill_name="Python",
                        assessed_level=SkillLevel.BEGINNER,
                        confidence=0.9,
                        source=EvidenceSource.ASSESSMENT,
                    )
                ]
            )

            mod.generate_dynamic_roadmap(
                career_goal="Data Analyst",
                available_study_minutes_per_day=60,
                current_skill_level=SkillLevel.BEGINNER,
                learner_competency=competency,
                market_context=_sample_market_context(),
            )

            mock_f3.assert_called_once()

    def test_applies_f4_to_scale_durations(self) -> None:
        roadmap = RoadmapGenerationOutput.model_validate(
            _valid_llm_dict()
        )

        with patch.object(
            mod.PersonalizedRoadmapGenerator, "generate", return_value=roadmap
        ), patch.object(
            mod, "adapt_roadmap_to_competency", return_value=roadmap
        ), patch.object(
            mod, "adapt_roadmap_to_study_time", side_effect=lambda ctx: ctx.roadmap
        ) as mock_f4:
            result = mod.generate_dynamic_roadmap(
                career_goal="Data Analyst",
                available_study_minutes_per_day=60,
                current_skill_level=SkillLevel.BEGINNER,
            )

            mock_f4.assert_called_once()

    def test_returns_roadmap_generation_output(self) -> None:
        with patch.object(
            mod.PersonalizedRoadmapGenerator, "generate"
        ) as mock_generate:
            mock_generate.return_value = RoadmapGenerationOutput.model_validate(
                _valid_llm_dict()
            )
            with patch.object(
                mod, "adapt_roadmap_to_competency", side_effect=lambda ctx: ctx.roadmap
            ), patch.object(
                mod, "adapt_roadmap_to_study_time", side_effect=lambda ctx: ctx.roadmap
            ):
                result = mod.generate_dynamic_roadmap(
                    career_goal="Data Analyst",
                    available_study_minutes_per_day=60,
                    current_skill_level=SkillLevel.BEGINNER,
                )
                assert isinstance(result, RoadmapGenerationOutput)
                assert result.career_goal_title == "Data Analyst"


# ---------------------------------------------------------------------------
# Interactive prompt tests
# ---------------------------------------------------------------------------

class TestInteractivePrompts:
    def test_prompt_competency_level_beginner(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr("builtins.input", lambda _="": "1")
        assert mod._prompt_competency_level() == SkillLevel.BEGINNER

    def test_prompt_competency_level_intermediate(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr("builtins.input", lambda _="": "2")
        assert mod._prompt_competency_level() == SkillLevel.INTERMEDIATE

    def test_prompt_competency_level_advanced(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr("builtins.input", lambda _="": "3")
        assert mod._prompt_competency_level() == SkillLevel.ADVANCED

    def test_prompt_study_minutes_valid(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr("builtins.input", lambda _="": "90")
        assert mod._prompt_study_minutes() == 90

    def test_prompt_current_skills_empty(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr("builtins.input", lambda _="": "")
        assert mod._prompt_current_skills() == []

    def test_prompt_current_skills_list(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr("builtins.input", lambda _="": "Python, SQL,  Excel ")
        assert mod._prompt_current_skills() == ["Python", "SQL", "Excel"]

    def test_prompt_market_context_declined(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr("builtins.input", lambda _="": "n")
        assert mod._prompt_market_context("Data Analyst") is None
