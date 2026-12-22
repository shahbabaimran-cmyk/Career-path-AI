"""Shared prerequisite graph for competency checks and roadmap sequencing."""

from app.agent_schemas import CareerTrack


DEPENDENCIES: dict[CareerTrack, dict[str, tuple[str, ...]]] = {
    CareerTrack.WEB_DEVELOPMENT: {
        "javascript": ("html-css",),
        "typescript": ("javascript",),
        "react": ("javascript", "html-css"),
        "nodejs": ("javascript",),
        "rest-apis": ("javascript", "nodejs"),
        "testing": ("javascript",),
        "docker": ("nodejs",),
    },
    CareerTrack.ML_AI_ENGINEERING: {
        "numpy": ("python",),
        "pandas": ("python", "numpy"),
        "scikit-learn": ("python", "numpy", "pandas"),
        "pytorch": ("python", "numpy"),
        "tensorflow": ("python", "numpy"),
        "rest-apis": ("python",),
        "llm-rag": ("python", "rest-apis"),
        "docker": ("python",),
    },
}


def expand_prerequisites(
    track: CareerTrack,
    skill_ids: set[str],
    available_skill_ids: set[str],
) -> set[str]:
    """Return selected skills plus prerequisites, validating the skill taxonomy."""
    selected = set(skill_ids)
    pending = list(selected)

    while pending:
        skill_id = pending.pop()
        if skill_id not in available_skill_ids:
            raise ValueError(f"Unknown market skill ID: {skill_id}")
        for prerequisite in DEPENDENCIES[track].get(skill_id, ()):
            if prerequisite not in available_skill_ids:
                raise ValueError(f"Unknown prerequisite skill ID: {prerequisite}")
            if prerequisite not in selected:
                selected.add(prerequisite)
                pending.append(prerequisite)

    return selected
