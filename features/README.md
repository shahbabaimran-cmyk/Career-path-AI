# Features

This directory contains feature-specific documentation and supporting resources for CareerPath AI.

Add a subdirectory for each feature when it needs its own specifications, design notes, or usage guidance.

## Market-driven roadmap adaptation

`module1_f2.py` exposes `MarketRoadmapAdaptationInput` and
`adapt_roadmap_to_market`. It compares previous and current `MarketContext`
records for the same target role. Changed and newly required skills need
caller-supplied replacement content; market skills no longer required are
removed. Other roadmap skills, topics, phases, IDs, and learning materials are
preserved.

The function returns the updated `RoadmapGenerationOutput` together with the
updated learning-material map. `learning_materials_by_skill_id` contains the
current resources, assessment definitions, and practice tasks keyed by market
skill ID. `regenerated_skills_by_market_id` supplies replacement `RoadmapSkill`
content and its target existing phase for every new or changed market skill.
Replacement resource IDs must match the skill's `resource_refs`, and each
resource must include that roadmap skill ID in `skill_ids`. Replacement
practice tasks are installed as phase portfolio tasks; assessments and
resources are returned separately because the shared roadmap schema does not
store those records.

An update creates a new roadmap version, records the current market snapshot,
and summarizes changed, added, or removed requirements. The adapter rejects
missing replacement content for affected skills, including dependencies and
shared practice tasks connected to a removed or changed section. New skills
must be placed in an existing phase; this adapter does not create phases. It
does not fetch market data or generate replacement content itself: a market
intelligence/content-generation caller supplies the snapshots and regenerated
learning materials. Historical `assessment_evidence_ids` are retained; they
are evidence references, not assessment definitions returned by this module.

## Competency adaptation

`module1_f3.py` exposes `CompetencyAdaptationInput` and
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
learning resources. It can be imported as `features.module1_f3` when the
repository root is on `sys.path`. No end-to-end integration with
`features/module1_f1.py` is implemented.

## Study-time adaptation

`module1_f4.py` exposes `StudyTimeAdaptationInput` and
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
applied to its validated output as a separate step. It can be imported as
`features.module1_f4` when the repository root is on `sys.path`.
