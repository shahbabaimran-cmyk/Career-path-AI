"""Extract transcript-grounded learning modules using the configured LLM."""

from __future__ import annotations

import json
import os
import re
from typing import Any
from uuid import uuid4

from pydantic import ValidationError

from app.agent_schemas import (
    CareerTrack,
    LearningModule,
    SkillLevel,
    TranscriptCitation,
    TranscriptClaim,
    TranscriptSkillMatch,
    YouTubeVideo,
)


MAX_EXTRACTION_TRANSCRIPT_CHARS = 32_000
_SPACE_PATTERN = re.compile(r"\s+")
_PREREQUISITE_PATTERN = re.compile(
    r"\bprerequisites?\b|\bbefore\b.{0,120}\b(?:learn|understand|know|master)\b",
    re.IGNORECASE,
)
_TEACHING_CUE_PATTERN = re.compile(
    r"\b(?:build|create|demonstrate|fit|implement|predict|train|use|write)\b",
    re.IGNORECASE,
)
_BEFORE_TARGET_PATTERN = re.compile(
    r"\bbefore\s+(.+?)[,;:]\s*(?:learn|understand|know|master)\b",
    re.IGNORECASE,
)


class TranscriptExtractionError(RuntimeError):
    """Transcript could not be converted into supported learning modules."""


def _normalize_quote(value: str) -> str:
    return _SPACE_PATTERN.sub(" ", value).strip().casefold()


def _is_before_target_skill(term: str, segment_text: str) -> bool:
    target_match = _BEFORE_TARGET_PATTERN.search(segment_text)
    if not target_match:
        return False
    return bool(
        re.search(
            r"(?<!\w)" + re.escape(term) + r"(?!\w)",
            target_match.group(1),
            re.IGNORECASE,
        )
    )


def _citation_is_supported(
    citation: dict[str, Any],
    transcript_segments: list[dict[str, Any]],
) -> bool:
    quote = citation.get("quote")
    try:
        start = float(citation["start_seconds"])
        end = float(citation["end_seconds"])
    except (KeyError, TypeError, ValueError):
        return False
    if not isinstance(quote, str) or not quote.strip() or start < 0 or end < start:
        return False

    normalized_quote = _normalize_quote(quote)
    if len(normalized_quote) < 8:
        return False
    for segment in transcript_segments:
        text = str(segment.get("text") or "")
        try:
            segment_start = float(segment.get("start_seconds", 0))
            segment_end = float(segment.get("end_seconds", segment_start))
        except (TypeError, ValueError):
            continue
        if (
            _normalize_quote(text).find(normalized_quote) >= 0
            and abs(start - segment_start) <= 2
            and abs(end - segment_end) <= 2
        ):
            return True
    return False


def _validated_citations(
    values: Any,
    transcript_segments: list[dict[str, Any]],
) -> list[TranscriptCitation]:
    if not isinstance(values, list):
        return []
    citations: list[TranscriptCitation] = []
    for value in values:
        if not isinstance(value, dict) or not _citation_is_supported(
            value, transcript_segments
        ):
            continue
        try:
            citations.append(TranscriptCitation.model_validate(value))
        except ValidationError:
            continue
    return citations


def _validated_claims(
    values: Any,
    transcript_segments: list[dict[str, Any]],
) -> list[TranscriptClaim]:
    if not isinstance(values, list):
        return []
    claims: list[TranscriptClaim] = []
    for value in values:
        if not isinstance(value, dict) or not isinstance(value.get("text"), str):
            continue
        evidence = _validated_citations(value.get("evidence"), transcript_segments)
        if not evidence:
            continue
        try:
            claims.append(
                TranscriptClaim(text=value["text"].strip(), evidence=evidence)
            )
        except ValidationError:
            continue
    return claims


def _validated_skill_matches(
    values: Any,
    valid_skill_terms: dict[str, set[str]],
    transcript_segments: list[dict[str, Any]],
    *,
    category: str,
) -> list[TranscriptSkillMatch]:
    expected_prerequisite = category == "prerequisites"
    evidence_by_skill: dict[str, list[TranscriptCitation]] = {}

    def matching_segment(citation: TranscriptCitation) -> dict[str, Any] | None:
        for segment in transcript_segments:
            try:
                start = float(segment.get("start_seconds", 0))
                end = float(segment.get("end_seconds", start))
            except (TypeError, ValueError):
                continue
            if (
                abs(citation.start_seconds - start) <= 2
                and abs(citation.end_seconds - end) <= 2
                and _normalize_quote(str(segment.get("text") or "")).find(
                    _normalize_quote(citation.quote)
                )
                >= 0
            ):
                return segment
        return None

    if isinstance(values, list):
        for value in values:
            if not isinstance(value, dict):
                continue
            skill_id = value.get("skill_id")
            if not isinstance(skill_id, str) or skill_id not in valid_skill_terms:
                continue
            for citation in _validated_citations(
                value.get("evidence"), transcript_segments
            ):
                segment = matching_segment(citation)
                if segment is None:
                    continue
                is_prerequisite = bool(
                    _PREREQUISITE_PATTERN.search(str(segment.get("text") or ""))
                )
                if is_prerequisite == expected_prerequisite and any(
                    re.search(
                        r"(?<!\w)" + re.escape(term) + r"(?!\w)",
                        citation.quote,
                        re.IGNORECASE,
                    )
                    for term in valid_skill_terms[skill_id]
                    if not (
                        expected_prerequisite
                        and _is_before_target_skill(
                            term,
                            str(segment.get("text") or ""),
                        )
                    )
                ):
                    evidence_by_skill.setdefault(skill_id, []).append(citation)

    for segment in transcript_segments:
        text = str(segment.get("text") or "").strip()
        is_prerequisite = bool(_PREREQUISITE_PATTERN.search(text))
        if is_prerequisite != expected_prerequisite:
            continue
        if not expected_prerequisite and not _TEACHING_CUE_PATTERN.search(text):
            continue
        try:
            start = max(0.0, float(segment.get("start_seconds", 0)))
            end = max(start, float(segment.get("end_seconds", start)))
        except (TypeError, ValueError):
            continue
        for skill_id, terms in valid_skill_terms.items():
            if any(
                re.search(
                    r"(?<!\w)" + re.escape(term) + r"(?!\w)",
                    text,
                    re.IGNORECASE,
                )
                and not (
                    expected_prerequisite
                    and _is_before_target_skill(term, text)
                )
                for term in terms
            ):
                citation = TranscriptCitation(
                    start_seconds=start,
                    end_seconds=end,
                    quote=text,
                )
                evidence_by_skill.setdefault(skill_id, []).append(citation)

    return [
        TranscriptSkillMatch(
            skill_id=skill_id,
            evidence=list(
                {
                    (citation.start_seconds, citation.end_seconds, citation.quote): citation
                    for citation in citations
                }.values()
            ),
        )
        for skill_id, citations in evidence_by_skill.items()
    ]


def _response_payload(response: object) -> dict[str, Any]:
    choices = getattr(response, "choices", None)
    if not choices:
        raise TranscriptExtractionError("LLM returned no extraction choices.")
    content = getattr(choices[0].message, "content", None)
    if not isinstance(content, str) or not content.strip():
        raise TranscriptExtractionError("LLM returned an empty module extraction.")
    try:
        payload = json.loads(content)
    except json.JSONDecodeError as exc:
        raise TranscriptExtractionError("LLM returned invalid JSON for modules.") from exc
    if not isinstance(payload, dict):
        raise TranscriptExtractionError("LLM module response must be a JSON object.")
    return payload


def extract_learning_module(
    track: CareerTrack,
    video: YouTubeVideo,
    transcript_segments: list[dict[str, Any]],
    skills: list[dict[str, Any]],
) -> LearningModule | None:
    """Create one module only from claims supported by exact transcript quotes."""
    valid_skill_terms = {
        str(skill["id"]): {
            str(term)
            for term in skill.get("terms", [skill.get("name", "")])
            if term
        }
        for skill in skills
    }
    segments: list[dict[str, Any]] = []
    consumed = 0
    for segment in transcript_segments:
        text = str(segment.get("text") or "").strip()
        if not text:
            continue
        remaining = MAX_EXTRACTION_TRANSCRIPT_CHARS - consumed
        if remaining <= 0:
            break
        text = text[:remaining]
        try:
            start = max(0.0, float(segment.get("start_seconds", 0)))
            end = max(start, float(segment.get("end_seconds", start)))
        except (TypeError, ValueError):
            continue
        segments.append(
            {"start_seconds": start, "end_seconds": end, "text": text}
        )
        consumed += len(text)
    if not segments:
        raise TranscriptExtractionError("Transcript has no timestamped segments.")

    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key:
        raise TranscriptExtractionError("GROQ_API_KEY is required for module extraction.")
    from groq import APIError, Groq

    try:
        model = os.getenv("TRANSCRIPT_EXTRACTION_MODEL", "openai/gpt-oss-20b").strip()
        client = Groq(api_key=api_key)
        response = client.chat.completions.create(
            model=model,
            temperature=0,
            max_completion_tokens=4096,
            reasoning_effort="low",
            response_format={"type": "json_object"},
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Extract a learning module only from the supplied transcript. "
                        "Do not infer facts absent from the transcript. Return a JSON "
                        "object containing every requested top-level key, even when its "
                        "value is an empty list or null. Every claim and skill match "
                        "needs an exact quote from one transcript segment and that "
                        "segment's exact timestamps. "
                        "Required keys: main_topics, technical_concepts, skills_taught, "
                        "prerequisites, practical_examples, learning_objectives, "
                        "estimated_difficulty, difficulty_evidence, "
                        "relevant_roadmap_phase, phase_evidence. Claim arrays contain "
                        "{text,evidence:[{start_seconds,end_seconds,quote}]}; skill "
                        "arrays contain {skill_id,evidence:[{start_seconds,end_seconds,quote}]}. "
                        "Use only supplied skill IDs, and select a skill only if its "
                        "name or supplied term appears in its cited quote. "
                        "Classify every explicitly mentioned supplied skill: include "
                        "skills explained, used, or demonstrated in skills_taught; "
                        "include skills named only as knowledge needed beforehand in "
                        "prerequisites, not skills_taught. In a 'before ... learn or "
                        "understand ...' statement, map each exact supplied skill term "
                        "to prerequisites. prerequisites must use {skill_id,evidence} "
                        "objects, never free-text items. estimated_difficulty must be "
                        "beginner, intermediate, "
                        "advanced, or null; if a level is explicitly stated, use it "
                        "with a citation. relevant_roadmap_phase must be null unless "
                        "the transcript explicitly supports a phase."
                    ),
                },
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "career_track": track.value,
                            "video_title": video.title,
                            "allowed_skills": [
                                {
                                    "skill_id": skill["id"],
                                    "name": skill["name"],
                                    "terms": skill.get("terms", [skill["name"]]),
                                }
                                for skill in skills
                            ],
                            "transcript_segments": segments,
                        },
                        ensure_ascii=False,
                    ),
                },
            ],
        )
    except APIError as exc:
        raise TranscriptExtractionError(
            f"LLM module extraction failed ({type(exc).__name__})."
        ) from exc

    payload = _response_payload(response)
    difficulty_value = payload.get("estimated_difficulty")
    try:
        difficulty = SkillLevel(difficulty_value) if difficulty_value else None
    except ValueError:
        difficulty = None
    citations = _validated_citations(payload.get("difficulty_evidence"), segments)
    if not citations:
        difficulty = None

    phase = payload.get("relevant_roadmap_phase")
    try:
        phase = int(phase) if phase is not None else None
        if phase is not None and phase < 1:
            phase = None
    except (TypeError, ValueError):
        phase = None
    phase_citations = _validated_citations(payload.get("phase_evidence"), segments)
    if not phase_citations:
        phase = None

    module = LearningModule(
        module_id=uuid4(),
        career_track=track,
        video_id=video.video_id,
        video_title=video.title,
        video_url=video.url,
        skills_taught=_validated_skill_matches(
            payload.get("skills_taught"),
            valid_skill_terms,
            segments,
            category="skills_taught",
        ),
        main_topics=_validated_claims(payload.get("main_topics"), segments),
        technical_concepts=_validated_claims(
            payload.get("technical_concepts"), segments
        ),
        prerequisites=_validated_skill_matches(
            payload.get("prerequisites"),
            valid_skill_terms,
            segments,
            category="prerequisites",
        ),
        practical_examples=_validated_claims(
            payload.get("practical_examples"), segments
        ),
        learning_objectives=_validated_claims(
            payload.get("learning_objectives"), segments
        ),
        estimated_difficulty=difficulty,
        difficulty_evidence=citations if difficulty else [],
        relevant_roadmap_phase=phase,
        phase_evidence=phase_citations if phase else [],
    )
    if not any(
        (
            module.skills_taught,
            module.main_topics,
            module.technical_concepts,
            module.practical_examples,
            module.learning_objectives,
        )
    ):
        return None
    return module
