from datetime import UTC, datetime

import pytest

from app.roadmap.schemas import (
    LearningResource,
    MarketContext,
    MarketSkillRequirement,
    PortfolioTask,
    RoadmapGenerationOutput,
    SkillLevel,
)
from features.module1_f2 import (
    MarketAssessment,
    MarketRoadmapAdaptationInput,
    RegeneratedMarketSkill,
    SkillLearningMaterials,
    adapt_roadmap_to_market,
)


def _market_context(
    snapshot_id: str,
    requirements: list[MarketSkillRequirement],
) -> MarketContext:
    return MarketContext(
        snapshot_id=snapshot_id,
        target_role="Web Developer",
        required_skills=requirements,
    )


def _roadmap() -> RoadmapGenerationOutput:
    return RoadmapGenerationOutput.model_validate(
        {
            "roadmap_id": "00000000-0000-0000-0000-000000000001",
            "version": 2,
            "based_on_version": 1,
            "career_goal_title": "Web Developer",
            "market_snapshot_id": "market-old",
            "phases": [
                {
                    "phase_id": "00000000-0000-0000-0000-000000000002",
                    "order": 1,
                    "title": "Web foundations",
                    "skills": [
                        {
                            "skill_id": "html",
                            "name": "HTML",
                            "market_skill_id": "html",
                            "topics": ["Semantic HTML", "Forms"],
                            "resource_refs": ["html-old"],
                        }
                    ],
                    "estimated_duration_days": 14,
                    "portfolio_tasks": [
                        {
                            "title": "Build a profile page",
                            "description": "Create a page using semantic HTML.",
                            "related_skill_ids": ["html"],
                        }
                    ],
                },
                {
                    "phase_id": "00000000-0000-0000-0000-000000000003",
                    "order": 2,
                    "title": "Frontend development",
                    "skills": [
                        {
                            "skill_id": "css",
                            "name": "CSS",
                            "market_skill_id": "css",
                            "topics": ["Selectors", "Layout"],
                        },
                        {
                            "skill_id": "excel",
                            "name": "Excel",
                            "market_skill_id": "excel",
                            "topics": ["Formulas"],
                        },
                    ],
                    "estimated_duration_days": 21,
                },
            ],
            "generated_at": datetime(2026, 11, 1, tzinfo=UTC),
        }
    )


def _replacement(
    skill_id: str,
    market_id: str,
    name: str,
    topics: list[str],
    phase_order: int | None,
    resource_id: str,
) -> RegeneratedMarketSkill:
    skill = {
        "skill_id": skill_id,
        "name": name,
        "market_skill_id": market_id,
        "topics": topics,
        "resource_refs": [resource_id],
    }
    return RegeneratedMarketSkill(
        skill=skill,
        phase_order=phase_order,
        learning_materials=SkillLearningMaterials(
            resources=[
                LearningResource(
                    resource_id=resource_id,
                    title=f"{name} guide",
                    url=f"https://example.test/{resource_id}",
                    resource_type="article",
                    skill_ids=[skill_id],
                )
            ],
            assessments=[
                MarketAssessment(
                    assessment_id=f"{market_id}-quiz",
                    title=f"{name} quiz",
                    description=f"Check understanding of {name}.",
                    assessment_type="quiz",
                )
            ],
            practices=[
                PortfolioTask(
                    title=f"Practice {name}",
                    description=f"Apply the updated {name} skills.",
                    related_skill_ids=[skill_id],
                )
            ],
        ),
    )


def _context() -> MarketRoadmapAdaptationInput:
    previous = _market_context(
        "market-old",
        [
            MarketSkillRequirement(
                skill_id="html",
                name="HTML",
                required_level=SkillLevel.BEGINNER,
            ),
            MarketSkillRequirement(
                skill_id="excel",
                name="Excel",
                required_level=SkillLevel.BEGINNER,
            ),
            MarketSkillRequirement(
                skill_id="css",
                name="CSS",
                required_level=SkillLevel.INTERMEDIATE,
            ),
        ],
    )
    current = _market_context(
        "market-new",
        [
            MarketSkillRequirement(
                skill_id="html",
                name="HTML",
                required_level=SkillLevel.ADVANCED,
            ),
            MarketSkillRequirement(
                skill_id="javascript",
                name="JavaScript",
                required_level=SkillLevel.INTERMEDIATE,
            ),
            MarketSkillRequirement(
                skill_id="css",
                name="CSS",
                required_level=SkillLevel.INTERMEDIATE,
            ),
        ],
    )
    html_assets = SkillLearningMaterials(
        resources=[
            LearningResource(
                resource_id="html-old",
                title="Old HTML guide",
                url="https://example.test/html-old",
                resource_type="article",
                skill_ids=["html"],
            )
        ],
        assessments=[
            MarketAssessment(
                assessment_id="html-old-quiz",
                title="Old HTML quiz",
                description="Old assessment.",
                assessment_type="quiz",
            )
        ],
    )
    return MarketRoadmapAdaptationInput(
        roadmap=_roadmap(),
        previous_market_context=previous,
        current_market_context=current,
        learning_materials_by_skill_id={
            "html": html_assets,
            "excel": SkillLearningMaterials(),
            "css": SkillLearningMaterials(),
        },
        regenerated_skills_by_market_id={
            "html": _replacement(
                "html",
                "html",
                "HTML",
                ["Accessible forms", "Semantic templates"],
                None,
                "html-current",
            ),
            "javascript": _replacement(
                "javascript",
                "javascript",
                "JavaScript",
                ["ES modules", "Asynchronous JavaScript"],
                2,
                "javascript-current",
            ),
        },
    )


def test_updates_only_changed_skills_and_their_learning_materials() -> None:
    context = _context()
    original = context.roadmap
    adapted, materials = adapt_roadmap_to_market(context)

    assert adapted.version == 3
    assert adapted.based_on_version == 2
    assert adapted.market_snapshot_id == "market-new"
    assert adapted.roadmap_id == original.roadmap_id
    assert [phase.phase_id for phase in adapted.phases] == [
        phase.phase_id for phase in original.phases
    ]
    assert adapted.phases[0].skills[0].topics == [
        "Accessible forms",
        "Semantic templates",
    ]
    assert adapted.phases[0].skills[0].resource_refs == ["html-current"]
    assert [task.title for task in adapted.phases[0].portfolio_tasks] == [
        "Practice HTML"
    ]
    assert [skill.skill_id for skill in adapted.phases[1].skills] == [
        "css",
        "javascript",
    ]
    assert adapted.phases[1].skills[0].topics == ["Selectors", "Layout"]
    assert [task.title for task in adapted.phases[1].portfolio_tasks] == [
        "Practice JavaScript"
    ]
    assert "excel" not in materials
    assert materials["html"].resources[0].resource_id == "html-current"
    assert materials["css"] == SkillLearningMaterials()
    assert materials["javascript"].assessments[0].assessment_id == "javascript-quiz"


def test_missing_replacement_content_is_an_explicit_error() -> None:
    context = _context()
    context.regenerated_skills_by_market_id.pop("html")

    with pytest.raises(ValueError, match="missing replacement content"):
        adapt_roadmap_to_market(context)


def test_removed_prerequisite_regenerates_its_dependent_skill() -> None:
    context = _context()
    excel_id = next(
        skill.skill_id
        for skill in context.roadmap.phases[1].skills
        if skill.skill_id == "excel"
    )
    context.roadmap.phases[1].skills[0].prerequisites = [excel_id]
    context.regenerated_skills_by_market_id["css"] = _replacement(
        "css",
        "css",
        "CSS",
        ["Modern layout"],
        None,
        "css-current",
    )

    adapted, _ = adapt_roadmap_to_market(context)

    css = next(
        skill
        for phase in adapted.phases
        for skill in phase.skills
        if skill.skill_id == "css"
    )
    assert css.prerequisites == []
    assert css.topics == ["Modern layout"]


def test_shared_practice_requires_replacement_for_each_linked_skill() -> None:
    context = _context()
    context.roadmap.phases[0].portfolio_tasks[0].related_skill_ids = [
        "html",
        "css",
    ]

    with pytest.raises(ValueError, match="missing replacement content for \\['css'\\]"):
        adapt_roadmap_to_market(context)


def test_metadata_only_market_refresh_versions_without_changing_content() -> None:
    roadmap = _roadmap()
    previous = _market_context(
        "market-old",
        [
            MarketSkillRequirement(
                skill_id="html",
                name="HTML",
                required_level=SkillLevel.BEGINNER,
            )
        ],
    )
    current = _market_context(
        "market-new",
        [
            MarketSkillRequirement(
                skill_id="html",
                name="HTML",
                required_level=SkillLevel.BEGINNER,
            )
        ],
    )
    adapted, _ = adapt_roadmap_to_market(
        MarketRoadmapAdaptationInput(
            roadmap=roadmap,
            previous_market_context=previous,
            current_market_context=current,
        )
    )

    assert adapted.version == roadmap.version + 1
    assert adapted.market_snapshot_id == "market-new"
    assert adapted.phases == roadmap.phases
