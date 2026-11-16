"""Integrated Dynamic Roadmap Generator (F1 + F3 + F4).

Located in the tests/ folder as requested. Integrates:
  1. Module 1 (F1): AI Roadmap Generation via Groq API.
  2. Module 3 (F3): Competency Adaptation.
  3. Module 4 (F4): Study-Time Budget Adaptation.
"""

from __future__ import annotations

import importlib
import os
import sys
from pathlib import Path
from typing import Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.roadmap.schemas import (
    LearnerCompetency,
    MarketContext,
    MarketSkillRequirement,
    RoadmapGenerationOutput,
    SkillLevel,
)

# Import F1, F3, F4 without modifying any module files.
module1_f1 = importlib.import_module("features.module1_f1")
PersonalizedRoadmapGenerator = module1_f1.PersonalizedRoadmapGenerator
generate_personalized_roadmap = module1_f1.generate_personalized_roadmap

MODULE3_PATH = PROJECT_ROOT / "features" / "module1_f3.py"
from importlib.util import module_from_spec, spec_from_file_location

spec_f3 = spec_from_file_location("module1_f3", MODULE3_PATH)
assert spec_f3 is not None and spec_f3.loader is not None
module1_f3 = module_from_spec(spec_f3)
spec_f3.loader.exec_module(module1_f3)
CompetencyAdaptationInput = module1_f3.CompetencyAdaptationInput
adapt_roadmap_to_competency = module1_f3.adapt_roadmap_to_competency

MODULE4_PATH = PROJECT_ROOT / "features" / "module1_f4.py"
spec_f4 = spec_from_file_location("module1_f4", MODULE4_PATH)
assert spec_f4 is not None and spec_f4.loader is not None
module1_f4 = module_from_spec(spec_f4)
spec_f4.loader.exec_module(module1_f4)
StudyTimeAdaptationInput = module1_f4.StudyTimeAdaptationInput
adapt_roadmap_to_study_time = module1_f4.adapt_roadmap_to_study_time


def generate_dynamic_roadmap(
    career_goal: str,
    available_study_minutes_per_day: int,
    current_skill_level: SkillLevel,
    current_skills: Optional[list[str]] = None,
    market_context: Optional[MarketContext | dict] = None,
    learner_competency: Optional[LearnerCompetency] = None,
    assessment_evidence_ids: Optional[list[str]] = None,
) -> RoadmapGenerationOutput:
    """Run the full F1 -> F3 -> F4 pipeline programmatically."""
    # Step 1: F1 - Generate initial personalized roadmap.
    roadmap = generate_personalized_roadmap(
        career_goal=career_goal,
        current_skills=current_skills or [],
        current_skill_level=current_skill_level,
        available_study_minutes_per_day=available_study_minutes_per_day,
        market_context=market_context,
        learner_competency=learner_competency,
        assessment_evidence_ids=assessment_evidence_ids or [],
    )

    # Step 2: F3 - Adapt to competency (if supplied).
    if learner_competency is not None:
        competency_by_skill = {
            skill.skill_id: skill.assessed_level
            for skill in learner_competency.skills
        }
        required_by_skill: dict[str, SkillLevel] = {}
        learning_steps: dict[str, dict[SkillLevel, list[str]]] = {}
        if market_context is not None and hasattr(market_context, "required_skills"):
            for req in market_context.required_skills:
                required_by_skill[req.skill_id] = req.required_level
                learning_steps[req.skill_id] = {
                    SkillLevel.BEGINNER: [f"Foundational {req.name}"],
                    SkillLevel.INTERMEDIATE: [f"Practical {req.name}"],
                    SkillLevel.ADVANCED: [f"Advanced {req.name}"],
                }
        if competency_by_skill or required_by_skill:
            f3_context = CompetencyAdaptationInput(
                roadmap=roadmap,
                competency_by_skill=competency_by_skill,
                required_competency_by_skill=required_by_skill,
                learning_steps_by_skill=learning_steps,
            )
            roadmap = adapt_roadmap_to_competency(f3_context)

    # Step 3: F4 - Adapt durations to study-time budget.
    f4_context = StudyTimeAdaptationInput(
        roadmap=roadmap,
        previous_available_study_minutes_per_day=available_study_minutes_per_day,
        available_study_minutes_per_day=available_study_minutes_per_day,
    )
    roadmap = adapt_roadmap_to_study_time(f4_context)
    return roadmap


def _prompt_market_context(career_goal: str) -> Optional[MarketContext]:
    """Optionally collect market context for the target role."""
    add_market = input(
        "Do you have market-required skills for this role? (y/n): "
    ).strip().lower()
    if add_market != "y":
        return None
    return None


def _prompt_competency_level() -> SkillLevel:
    """Ask user for current competency level."""
    print("\nSelect your current competency level:")
    print("  1. Beginner")
    print("  2. Intermediate")
    print("  3. Advanced")
    while True:
        choice = input("Enter 1, 2, or 3 (default 1): ").strip()
        if not choice or choice == "1":
            return SkillLevel.BEGINNER
        if choice == "2":
            return SkillLevel.INTERMEDIATE
        if choice == "3":
            return SkillLevel.ADVANCED
        print("Invalid choice. Please enter 1, 2, or 3.")


def _prompt_study_minutes() -> int:
    """Ask user for available daily study minutes."""
    while True:
        raw = input("How many minutes per day can you study? (default 60): ").strip()
        if not raw:
            return 60
        try:
            minutes = int(raw)
            if 1 <= minutes <= 1440:
                return minutes
        except ValueError:
            pass
        print("Please enter a whole number between 1 and 1440.")


def _prompt_current_skills() -> list[str]:
    """Ask user for existing skills."""
    raw = input(
        "List skills you already know (comma-separated, or press Enter to skip): "
    ).strip()
    if not raw:
        return []
    return [s.strip() for s in raw.split(",") if s.strip()]


def run_dynamic_roadmap_generator() -> RoadmapGenerationOutput:
    """Interactive CLI for generating and adapting a personalized roadmap."""
    print("=== CareerPath AI - Dynamic Roadmap Generator (F1 + F3 + F4) ===\n")

    if not os.getenv("GROQ_API_KEY"):
        print("Warning: GROQ_API_KEY environment variable is not set.")
        api_key_input = input("Enter your GROQ_API_KEY (or press Enter to abort): ").strip()
        if not api_key_input:
            raise ValueError("GROQ_API_KEY is not set. Cannot generate roadmap.")
        os.environ["GROQ_API_KEY"] = api_key_input

    career_goal = input("1. What is your career goal? (e.g. Data Analyst): ").strip()
    if not career_goal:
        career_goal = "Data Analyst"
        print(f"No goal entered. Defaulting to: {career_goal}")

    current_skill_level = _prompt_competency_level()
    current_skills = _prompt_current_skills()
    available_study_minutes_per_day = _prompt_study_minutes()

    print(f"\nGenerating personalized roadmap for '{career_goal}'...")
    print(f"Level: {current_skill_level}, Study time: {available_study_minutes_per_day} mins/day\n")

    try:
        # Step 1: Generate initial roadmap via F1
        roadmap = generate_personalized_roadmap(
            career_goal=career_goal,
            current_skills=current_skills,
            current_skill_level=current_skill_level,
            available_study_minutes_per_day=available_study_minutes_per_day,
        )
    except Exception as exc:
        print(f"\n[Error] Roadmap generation failed: {exc}")
        print("Tip: Ensure your GROQ_API_KEY is valid and has sufficient quota, and check network connectivity.")
        raise

    # Step 2: Adapt phase durations via F4
    f4_context = StudyTimeAdaptationInput(
        roadmap=roadmap,
        previous_available_study_minutes_per_day=available_study_minutes_per_day,
        available_study_minutes_per_day=available_study_minutes_per_day,
    )
    roadmap = adapt_roadmap_to_study_time(f4_context)

    print(f"=== Generated Roadmap: {roadmap.career_goal_title} ===")
    print(f"Roadmap ID: {roadmap.roadmap_id}")
    print(f"Total Phases: {len(roadmap.phases)}")
    for phase in roadmap.phases:
        print(f"\n[Phase {phase.order}] {phase.title} (~{phase.estimated_duration_days} days)")
        for skill in phase.skills:
            print(f"  • {skill.name} (ID: {skill.skill_id})")
            for topic in skill.topics:
                print(f"    - {topic}")
        for task in phase.portfolio_tasks:
            print(f"  🎯 Portfolio Task: {task.title} - {task.description}")

    return roadmap


if __name__ == "__main__":
    run_dynamic_roadmap_generator()
