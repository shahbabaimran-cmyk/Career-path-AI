# Features

This directory contains feature-specific documentation and supporting resources for CareerPath AI.

Add a subdirectory for each feature when it needs its own specifications, design notes, or usage guidance.

## Competency adaptation

`module1-f3.py` exposes `CompetencyAdaptationInput` and
`adapt_roadmap_to_competency`. The input accepts an existing
`RoadmapGenerationOutput`, competency and required-level maps keyed by a
roadmap skill's `market_skill_id` (preferred) or normalized skill name,
candidate learning steps by skill and `SkillLevel`, and completed topic text
by skill.

The function returns a validated `RoadmapGenerationOutput`. For a learner
below the required level, it selects caller-supplied steps at each level from
the learner's current level through the required level, in ascending order.
At the required level, it selects only that level's steps. If competency is
above the requirement, it leaves the roadmap unchanged rather than adding
lower-level material. If competency, required level, or any needed step tier
is missing, it leaves that skill's existing topics unchanged.

When topics change, the function increments the roadmap version, sets
`based_on_version` to the prior version, and preserves the roadmap and phase
UUIDs and other roadmap fields. Completed topic text is retained before the
selected learning steps and duplicate text is removed. Completion status
remains caller-owned because the shared output schema has no progress fields;
the caller must persist and return that status separately.

Topics do not have separate identifiers in the shared schema. Callers must
identify completed topics by their text and provide:

- Per-skill learner competency and required competency, keyed by
  `market_skill_id` when available or normalized skill name otherwise.
- A non-empty list of learning-step text for every level needed to close the
  gap. For example, beginner-to-advanced requires beginner, intermediate, and
  advanced steps; if a required tier is missing, that skill is left unchanged.
- Completed topic text for each skill. The module preserves matching completed
  topic content, but the caller remains responsible for authoritative progress
  status and persistence.

This module does not assess competency, author learning steps, or retrieve
learning resources. Because the filename contains a hyphen, consumers must load
it by path (for example with `importlib.util.spec_from_file_location`) rather
than a dotted Python import. No end-to-end integration with
`features/module1_f1.py` is implemented.

## Study-time adaptation

`module1-f4.py` exposes `StudyTimeAdaptationInput` and
`adapt_roadmap_to_study_time`. The context takes a validated roadmap, the daily
study minutes used as the basis for its current phase estimates, and the
learner's new available minutes. Both minute values use the same 1–1440 range
as `RoadmapGenerationInput.available_study_minutes_per_day`.

The adapter scales each phase's `estimated_duration_days` by the ratio of
previous to newly available daily minutes, rounds fractional days up, and keeps
each estimate at least one day. It preserves roadmap content and identifiers.
When at least one estimate changes, it increments the roadmap version, records
the prior version, updates the generation time, and describes the new daily
availability in `change_summary`. If no estimates change, it returns the
existing roadmap without creating a version.

The current shared output has no per-topic effort, daily schedule, or study-time
baseline field. Callers must therefore retain and supply the prior daily
minutes, and this feature adapts phase-level estimates only; it does not assign
minutes to topics. The adapter does not alter competency adaptation and can be
applied to its validated output as a separate step. Like the competency module,
the hyphenated filename should be loaded by path rather than dotted import.