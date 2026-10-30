"""Feature 1: generate a personalized roadmap that conforms to the shared schemas."""

import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Optional
from uuid import uuid4

from dotenv import load_dotenv
from groq import Groq
from pydantic import ValidationError

# Direct execution places features/ on sys.path, not the repository root.
# Preserve package imports while also supporting that VS Code run mode.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.roadmap.schemas import (
    EvidenceSource,
    LearnerCompetency,
    MarketContext,
    RoadmapGenerationInput,
    RoadmapGenerationOutput,
    SkillLevel,
)

load_dotenv()


class PersonalizedRoadmapGenerator:
    """Generate and validate a roadmap using the shared Pydantic contracts."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
    ) -> None:
        api_key = api_key or os.getenv("GROQ_API_KEY")
        if not api_key:
            raise ValueError("GROQ_API_KEY is not set")

        self.model = model or os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
        self.client = Groq(api_key=api_key)

    @staticmethod
    def _build_system_prompt() -> str:
        """Use the output model's own JSON Schema to avoid a duplicate contract."""
        schema = json.dumps(
            RoadmapGenerationOutput.model_json_schema(),
            ensure_ascii=False,
            separators=(",", ":"),
        )

        return f"""You are CareerPath AI's roadmap-planning component.
Create a practical, personalized learning roadmap for the learner's target career.
Return exactly one JSON object. Do not return Markdown, comments, or extra text.

CONTRACT
The JSON object MUST conform to this exact Pydantic JSON Schema. Do not add,
rename, omit, or change fields or types:
{schema}

PLANNING RULES
1. Build the roadmap for the exact career goal in the input. Use the supplied
   market context as the source of market requirements when it is present.
2. Include relevant market-required skills. Reuse each matching requirement's
   exact skill_id and set market_skill_id to that same supplied ID. For skills
   not present in market context, create a unique lowercase kebab-case skill_id
   and set market_skill_id to null.
3. Do not invent market requirements, market snapshot IDs, assessment evidence,
   resource IDs, learner achievements, or assessment results.
4. Treat current_skills as self-reported and current_skill_level as the overall
   starting level. Use learner_competency exactly as supplied; give assessment
   and project evidence more weight than unsupported self-reports. Never claim
   verification that the evidence does not establish.
5. Do not automatically omit a required skill just because it appears in
   current_skills. Avoid repeating its basics unless evidence suggests a gap;
   plan only the progression needed to reach the market-required level.
6. Every skill_id must be unique. Every prerequisite must be another skill_id
   in this roadmap and must appear in an earlier phase. Never use skill names
   as prerequisite values. Do not create circular dependencies.
7. Every related_skill_ids value must refer to a skill_id in this roadmap.
8. No resources are supplied to this feature yet. Therefore every skill's
   resource_refs MUST be an empty list. Do not generate placeholder resource IDs.
9. Use 3-5 phases where the goal and supplied requirements reasonably support
   that length. Keep phase order consecutive from 1. Put no more than 3 skills
   in a phase, use 3-5 specific topics per skill, and include at most one
   practical portfolio task per phase.
10. Topics must be concrete and progressive, not vague labels such as
    "basics" or "advanced concepts". Portfolio tasks must demonstrate the
    phase's skills and reference only their valid skill IDs.
11. Estimate realistic phase durations in whole days, based on the supplied
    available study minutes per day. Every duration must be greater than zero.
12. Use only supplied assessment evidence IDs. If none are supplied, return an
    empty assessment_evidence_ids list. For a new roadmap, use version 1,
    based_on_version null, and change_summary null.
13. Use valid UUID strings for roadmap_id and each phase_id. Set generated_at
    to a UTC ISO-8601 timestamp. The application will normalize system-owned
    metadata after validation.

Do not claim that this feature searched the live job market or retrieved
learning resources. It only plans from the data included in the input."""

    @staticmethod
    def _build_user_prompt(input_data: RoadmapGenerationInput) -> str:
        payload = input_data.model_dump(mode="json", exclude_none=True)
        payload_json = json.dumps(
            payload,
            ensure_ascii=False,
            separators=(",", ":"),
        )
        return f"Generate the roadmap using only this input data:\n{payload_json}"

    @staticmethod
    def _assessment_evidence_ids(input_data: RoadmapGenerationInput) -> list[str]:
        """Collect only assessment evidence IDs explicitly supplied by the caller."""
        ids = list(input_data.assessment_evidence_ids)
        if input_data.learner_competency is not None:
            ids.extend(
                skill.evidence_id
                for skill in input_data.learner_competency.skills
                if skill.source == EvidenceSource.ASSESSMENT
                and skill.evidence_id is not None
            )
        return list(dict.fromkeys(ids))

    @classmethod
    def _normalize_system_fields(
        cls,
        data: dict,
        input_data: RoadmapGenerationInput,
    ) -> None:
        """Set values owned by the application, not by the language model."""
        data["roadmap_id"] = str(uuid4())
        data["version"] = 1
        data["based_on_version"] = None
        data["generated_at"] = datetime.now(UTC).isoformat()

        phases = data.get("phases")
        if isinstance(phases, list):
            for phase in phases:
                if isinstance(phase, dict):
                    phase["phase_id"] = str(uuid4())

        data["career_goal_title"] = input_data.career_goal
        data["market_snapshot_id"] = (
            input_data.market_context.snapshot_id
            if input_data.market_context is not None
            else None
        )
        data["assessment_evidence_ids"] = cls._assessment_evidence_ids(input_data)
        data["version"] = 1
        data["based_on_version"] = None
        data["change_summary"] = None

    @staticmethod
    def _validate_references(
        output: RoadmapGenerationOutput,
        input_data: RoadmapGenerationInput,
    ) -> None:
        """Validate relationships that the shared schema does not fully express."""
        phase_by_skill = {
            skill.skill_id: phase.order
            for phase in output.phases
            for skill in phase.skills
        }
        valid_skill_ids = set(phase_by_skill)

        valid_market_ids = (
            {skill.skill_id for skill in input_data.market_context.required_skills}
            if input_data.market_context is not None
            else set()
        )

        for phase in output.phases:
            for skill in phase.skills:
                if skill.market_skill_id is not None:
                    if skill.market_skill_id not in valid_market_ids:
                        raise ValueError(
                            f"Unknown market_skill_id '{skill.market_skill_id}' "
                            "was not supplied in market_context"
                        )

                if skill.resource_refs:
                    raise ValueError(
                        "resource_refs must be empty because this feature has "
                        "not received resource records"
                    )

                unknown_prerequisites = [
                    prerequisite_id
                    for prerequisite_id in skill.prerequisites
                    if prerequisite_id not in valid_skill_ids
                ]
                if unknown_prerequisites:
                    raise ValueError(
                        f"Skill '{skill.skill_id}' references unknown "
                        f"prerequisites: {unknown_prerequisites}"
                    )

                invalid_prerequisites = [
                    prerequisite_id
                    for prerequisite_id in skill.prerequisites
                    if phase_by_skill[prerequisite_id] >= phase.order
                ]
                if invalid_prerequisites:
                    raise ValueError(
                        f"Skill '{skill.skill_id}' has prerequisites that are "
                        f"not in earlier phases: {invalid_prerequisites}"
                    )

            for task in phase.portfolio_tasks:
                unknown_ids = set(task.related_skill_ids) - valid_skill_ids
                if unknown_ids:
                    raise ValueError(
                        "Portfolio task references unknown skill IDs: "
                        f"{sorted(unknown_ids)}"
                    )

    @classmethod
    def _parse_response(
        cls,
        response_text: str,
        input_data: RoadmapGenerationInput,
    ) -> RoadmapGenerationOutput:
        json_text = response_text.strip()
        if json_text.startswith("```"):
            first_line_end = json_text.find("\n")
            if first_line_end >= 0:
                json_text = json_text[first_line_end + 1:].strip()
            if json_text.endswith("```"):
                json_text = json_text[:-3].rstrip()

        try:
            data = json.loads(json_text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Groq returned invalid JSON: {exc}") from exc

        if not isinstance(data, dict):
            raise ValueError("The roadmap response must be a JSON object")

        cls._normalize_system_fields(data, input_data)

        try:
            output = RoadmapGenerationOutput.model_validate(data)
        except ValidationError as exc:
            raise ValueError(f"Roadmap does not match schemas.py: {exc}") from exc

        cls._validate_references(output, input_data)
        return output

    def generate(self, input_data: RoadmapGenerationInput) -> RoadmapGenerationOutput:
        """Generate a schema-valid roadmap, retrying once after validation failure."""
        system_prompt = self._build_system_prompt()
        base_user_prompt = self._build_user_prompt(input_data)
        previous_error: Optional[str] = None

        for attempt in range(2):
            user_prompt = base_user_prompt
            if previous_error:
                user_prompt += (
                    "\nYour previous response failed local validation. Correct "
                    "the following issue and return the complete JSON object: "
                    f"{previous_error}"
                )

            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.2,
                max_tokens=6000,
                response_format={"type": "json_object"},
            )

            response_text = response.choices[0].message.content
            if not response_text:
                raise ValueError("Groq returned an empty roadmap response")

            try:
                return self._parse_response(response_text, input_data)
            except ValueError as exc:
                if attempt == 1:
                    raise
                previous_error = str(exc)

        raise RuntimeError("Roadmap generation ended without a result")


def generate_personalized_roadmap(
    career_goal: str,
    current_skills: list[str],
    current_skill_level: SkillLevel,
    available_study_minutes_per_day: int,
    market_context: Optional[dict | MarketContext] = None,
    assessment_evidence_ids: Optional[list[str]] = None,
    learner_competency: Optional[LearnerCompetency] = None,
) -> RoadmapGenerationOutput:
    """Build validated input data and generate a personalized roadmap."""
    if isinstance(market_context, MarketContext):
        market_context_data = market_context
    elif market_context is not None:
        market_data = dict(market_context)
        market_data.setdefault("target_role", career_goal)
        market_context_data = MarketContext.model_validate(market_data)
    else:
        market_context_data = None

    input_data = RoadmapGenerationInput(
        career_goal=career_goal,
        current_skills=current_skills,
        current_skill_level=current_skill_level,
        available_study_minutes_per_day=available_study_minutes_per_day,
        market_context=market_context_data,
        assessment_evidence_ids=assessment_evidence_ids or [],
        learner_competency=learner_competency,
    )
    return PersonalizedRoadmapGenerator().generate(input_data)


if __name__ == "__main__":
    sample_market_context = {
        "snapshot_id": "demo-market-snapshot",
        "target_role": "Frontend Web Developer",
        "required_skills": [
            {
                "skill_id": "html",
                "name": "HTML",
                "required_level": "beginner",
            },
            {
                "skill_id": "css",
                "name": "CSS",
                "required_level": "beginner",
            },
        ],
    }

    result = generate_personalized_roadmap(
        career_goal="Frontend Web Developer",
        current_skills=["HTML", "CSS"],
        current_skill_level=SkillLevel.BEGINNER,
        available_study_minutes_per_day=80,
        market_context=sample_market_context,
    )

    print(result.model_dump_json(indent=2))
