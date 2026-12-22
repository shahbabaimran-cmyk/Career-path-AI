"""Combine assessment gaps and live market evidence into a versioned roadmap."""

from __future__ import annotations

from datetime import UTC, datetime
from math import ceil
from uuid import uuid4

from app.agent_schemas import (
    AssessmentReport,
    CareerTrack,
    MarketSkillRecord,
    MarketProfile,
    RoadmapAgentResult,
)
from app.roadmap.schemas import (
    PortfolioTask,
    RoadmapGenerationOutput,
    RoadmapPhase,
    RoadmapSkill,
    SkillLevel,
)
from app.roadmap.prerequisites import DEPENDENCIES, expand_prerequisites
from agents.market_intelligence import (
    SKILLS,
    collect_market_profile,
)


_TOPICS: dict[str, tuple[str, str, str]] = {
    "html-css": (
        "Build accessible semantic page structures and validated forms",
        "Create responsive layouts with CSS Grid, Flexbox, and media queries",
        "Audit keyboard navigation and browser rendering with developer tools",
    ),
    "javascript": (
        "Use modules, functions, objects, and browser APIs in a small feature",
        "Handle asynchronous requests, failures, and typed form input",
        "Test a user interaction and profile its browser performance",
    ),
    "typescript": (
        "Model API payloads with interfaces, unions, and generics",
        "Narrow unknown values and validate data at application boundaries",
        "Configure strict TypeScript for a multi-module application",
    ),
    "react": (
        "Compose reusable components with props and controlled state",
        "Manage effects and loading/error states without stale updates",
        "Test accessible components and optimize unnecessary renders",
    ),
    "nodejs": (
        "Build a small Node.js service with validated request handlers",
        "Use asynchronous I/O and centralized error handling",
        "Add integration tests and structured application logging",
    ),
    "rest-apis": (
        "Design resource-oriented endpoints and appropriate HTTP status codes",
        "Validate JSON requests and handle pagination and failures",
        "Document and test an API contract used by a client",
    ),
    "sql": (
        "Write filtered queries with joins and aggregate functions",
        "Design relational tables with keys and integrity constraints",
        "Inspect query plans and add indexes for measured bottlenecks",
    ),
    "git": (
        "Create focused commits and use branches for isolated work",
        "Resolve merge conflicts and review a pull request",
        "Automate checks with a branch-protection workflow",
    ),
    "testing": (
        "Write unit tests for deterministic application logic",
        "Test UI and API behavior at integration boundaries",
        "Use coverage and mutation signals to target important gaps",
    ),
    "docker": (
        "Build a minimal container image for an application",
        "Use non-root execution and separate runtime configuration",
        "Run health checks and publish a reproducible deployment image",
    ),
    "python": (
        "Write typed Python modules and manage dependencies in a virtual environment",
        "Validate inputs and handle failures with focused tests",
        "Profile a Python workflow and improve its measured bottleneck",
    ),
    "numpy": (
        "Create and index arrays with explicit shapes and dtypes",
        "Use vectorized operations and broadcasting for numerical work",
        "Check numerical stability and benchmark array transformations",
    ),
    "pandas": (
        "Load, inspect, and validate tabular datasets",
        "Clean missing values and build reproducible feature transformations",
        "Use grouped analysis and avoid data leakage in preprocessing",
    ),
    "scikit-learn": (
        "Build a preprocessing and estimator pipeline",
        "Compare models with cross-validation and task-appropriate metrics",
        "Tune a baseline while preserving a held-out evaluation set",
    ),
    "pytorch": (
        "Build a tensor-based training loop with autograd",
        "Track validation metrics and prevent training/evaluation leakage",
        "Save, reload, and profile a reproducible model artifact",
    ),
    "tensorflow": (
        "Create a Keras model with an explicit input and output contract",
        "Track validation metrics and use callbacks for training control",
        "Export and test a versioned inference model",
    ),
    "llm-rag": (
        "Prepare source documents and split them into retrievable passages",
        "Retrieve relevant context and cite it in generated responses",
        "Evaluate retrieval quality, groundedness, and failure cases",
    ),
}

_ORDER = {
    CareerTrack.WEB_DEVELOPMENT: (
        "html-css", "javascript", "typescript", "react", "nodejs",
        "rest-apis", "sql", "git", "testing", "docker",
    ),
    CareerTrack.ML_AI_ENGINEERING: (
        "python", "numpy", "pandas", "sql", "scikit-learn", "pytorch",
        "tensorflow", "llm-rag", "rest-apis", "docker",
    ),
}

_LEVEL_INDEX = {
    SkillLevel.BEGINNER: 0,
    SkillLevel.INTERMEDIATE: 1,
    SkillLevel.ADVANCED: 2,
}


class RoadmapAgentError(ValueError):
    """Market or assessment evidence is insufficient to create a grounded plan."""


_DEPENDENCIES = DEPENDENCIES


def _topics_for_level(skill_id: str, level: SkillLevel) -> list[str]:
    topics = _TOPICS.get(skill_id)
    if topics is None:
        return [
            "Build a small working example and document its behavior",
            "Add focused tests and handle common failure cases",
            "Integrate the tool into a reviewed portfolio project",
        ]
    if level == SkillLevel.BEGINNER:
        return list(topics)
    if level == SkillLevel.INTERMEDIATE:
        return [topics[1], topics[2]]
    return [topics[2]]


def _include_prerequisites(
    track: CareerTrack,
    selected_skill_ids: set[str],
) -> set[str]:
    taxonomy_ids = {skill["id"] for skill in SKILLS[track]}
    try:
        return expand_prerequisites(track, selected_skill_ids, taxonomy_ids)
    except ValueError as exc:
        raise RoadmapAgentError(str(exc)) from exc


def _dependency_layers(
    track: CareerTrack,
    selected_skill_ids: set[str],
) -> list[list[str]]:
    pending = set(selected_skill_ids)
    completed: set[str] = set()
    layers: list[list[str]] = []

    while pending:
        ready = [
            skill_id
            for skill_id in _ORDER[track]
            if skill_id in pending
            and all(
                prerequisite in completed
                for prerequisite in _DEPENDENCIES[track].get(skill_id, ())
            )
        ]
        if not ready:
            raise RoadmapAgentError(
                "The selected roadmap skills have missing or cyclic prerequisites."
            )
        layers.append(ready)
        completed.update(ready)
        pending.difference_update(ready)

    return layers


def _topics_for_skill(
    skill_id: str,
    market_skill: MarketSkillRecord | None,
    level: SkillLevel,
) -> list[str]:
    transcript_topics = market_skill.learning_topics if market_skill else []
    curriculum_topics = _topics_for_level(skill_id, level)
    return list(dict.fromkeys([*transcript_topics, *curriculum_topics]))[:3]


def _create_roadmap(
    track: CareerTrack,
    profile: MarketProfile,
    assessment: AssessmentReport,
    available_minutes: int,
    selected_skill_ids: set[str],
    career_goal_title: str | None,
    video_topics: dict[str, list[str]],
) -> RoadmapGenerationOutput:
    level_by_id = {skill.skill_id: skill.assessed_level for skill in assessment.skills}
    taxonomy_by_id = {skill["id"]: skill for skill in SKILLS[track]}
    market_skills_by_id = {skill.skill_id: skill for skill in profile.skills}
    skill_groups = _dependency_layers(track, selected_skill_ids)
    phases: list[RoadmapPhase] = []

    for phase_order, group in enumerate(skill_groups, start=1):
        roadmap_skills: list[RoadmapSkill] = []
        for skill_id in group:
            market_skill = market_skills_by_id.get(skill_id)
            level = level_by_id.get(skill_id, SkillLevel.BEGINNER)
            roadmap_skills.append(
                RoadmapSkill(
                    skill_id=skill_id,
                    name=(
                        market_skill.name
                        if market_skill
                        else taxonomy_by_id[skill_id]["name"]
                    ),
                    topics=list(dict.fromkeys([
                        *video_topics.get(skill_id, []),
                        *_topics_for_skill(skill_id, market_skill, level),
                    ]))[:4],
                    prerequisites=[
                        prerequisite
                        for prerequisite in _DEPENDENCIES[track].get(skill_id, ())
                        if prerequisite in selected_skill_ids
                    ],
                    market_skill_id=(
                        skill_id
                        if market_skill and market_skill.required_mentions > 0
                        else None
                    ),
                )
            )

        related_ids = group
        task_title = (
            "Build a portfolio milestone: "
            + ", ".join(skill.name for skill in roadmap_skills)
        )
        phase = RoadmapPhase(
            phase_id=uuid4(),
            order=phase_order,
            title=(
                f"Phase {phase_order}: "
                + ", ".join(skill.name for skill in roadmap_skills)
            ),
            skills=roadmap_skills,
            estimated_duration_days=max(
                1,
                ceil(sum(len(skill.topics) * 90 for skill in roadmap_skills) / available_minutes),
            ),
            portfolio_tasks=[
                PortfolioTask(
                    title=task_title,
                    description=(
                        "Create a small working project that demonstrates the listed "
                        "skills, includes a README, and has at least one reproducible test."
                    ),
                    related_skill_ids=related_ids,
                )
            ],
        )
        phases.append(phase)

    return RoadmapGenerationOutput(
        roadmap_id=uuid4(),
        version=1,
        career_goal_title=career_goal_title
        or (
            "Web Development"
            if track == CareerTrack.WEB_DEVELOPMENT
            else "ML/AI Engineering"
        ),
        phases=phases,
        market_snapshot_id=profile.snapshot_id,
        assessment_evidence_ids=[str(assessment.assessment_id)],
        generated_at=datetime.now(UTC),
    )


def build_market_aligned_roadmap(
    track: CareerTrack,
    assessment: AssessmentReport,
    available_minutes: int,
    market_profile: MarketProfile | None = None,
    career_goal_title: str | None = None,
    video_topics: dict[str, list[str]] | None = None,
) -> RoadmapAgentResult:
    """Build a roadmap from required job skills, assessment gaps, and transcripts."""
    if assessment.career_track != track:
        raise RoadmapAgentError("The assessment career track does not match the roadmap.")
    if available_minutes < 1 or available_minutes > 1440:
        raise RoadmapAgentError("Available study time must be between 1 and 1440 minutes.")

    profile = market_profile or collect_market_profile(track)
    levels = {skill.skill_id: skill.assessed_level for skill in assessment.skills}
    taxonomy_ids = {skill["id"] for skill in SKILLS[track]}
    assessed_ids = set(levels)
    if not assessed_ids.issubset(taxonomy_ids):
        raise RoadmapAgentError("Assessment contains skills outside the selected career track.")

    candidates = [skill for skill in profile.skills if skill.required_mentions > 0]
    if not candidates:
        raise RoadmapAgentError(
            "No explicit required skills were extracted from current job postings. "
            "Refresh market data or choose another career track."
        )

    def priority(skill) -> float:
        level = levels.get(skill.skill_id, SkillLevel.BEGINNER)
        gap_weight = 1 - (_LEVEL_INDEX[level] * 0.35)
        return skill.required_mentions * gap_weight

    candidates.sort(key=lambda skill: (-priority(skill), skill.name.casefold()))
    selected = candidates[:9]
    selected_skill_ids = _include_prerequisites(
        track,
        {skill.skill_id for skill in selected} | (set(video_topics or {}) & taxonomy_ids),
    )
    roadmap = _create_roadmap(
        track,
        profile,
        assessment,
        available_minutes,
        selected_skill_ids,
        career_goal_title,
        video_topics or {},
    )
    prioritized = [skill.name for skill in selected]
    transcript_topic_count = sum(bool(skill.learning_topics) for skill in selected)
    prioritization_note = (
        "Job-required skills are prioritized against assessment gaps. "
        "Each phase follows the prerequisite skills needed before its next skills."
    )
    prioritization_note += (
        f" Caption-derived topics are included for {transcript_topic_count} roadmap skills."
        if transcript_topic_count
        else " No accessible video captions contributed topics to this roadmap."
    )

    return RoadmapAgentResult(
        roadmap=roadmap,
        market_profile=profile,
        assessment=assessment,
        prioritized_skills=prioritized,
        prioritization_note=prioritization_note,
    )
