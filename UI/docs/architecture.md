# CareerPath AI Architecture

## Source and confidence

This document summarizes all nine slides in
[`CareerPath_AI_Flowchart_Black_Organized_Features.pptx`](./CareerPath_AI_Flowchart_Black_Organized_Features.pptx).
All slides contain extractable text and editable diagram shapes. No embedded
media or image-only slides were found. The flowchart is the primary architecture
reference; this document does not add components beyond it.

## Architecture in simple English

The student uses the frontend to provide a career goal, profile, study-time
constraints, assessments, and other evidence. The frontend calls the Backend /
API, which validates requests, applies business logic, reads and writes
structured data, and triggers workflows.

The LangGraph Supervisor maintains workflow state, routes tasks among agents,
handles conditional paths, validates agent outputs, and controls retry and
update loops. The named agents are:

- **Assessment Agent** — creates diagnostic tasks, evaluates submissions,
  estimates competency, and updates learner evidence.
- **Market Intelligence Agent** — gathers job-market evidence, extracts role
  skill requirements, and detects relevant changes.
- **Skill-Gap Agent** — compares learner competency with role requirements and
  prioritizes gaps.
- **Resource / RAG Agent** — retrieves and ranks learning resources grounded in
  relevant evidence.
- **Dynamic Roadmap Agent** — sequences prerequisites, adapts a learning plan,
  versions it, and regenerates affected sections.
- **Project / Portfolio Module** — recommends practical projects, defines
  milestones, and tracks evidence of progress.

The diagram separates persistent structured learner state (PostgreSQL) from
semantic retrieval (a vector database). Structured state includes profiles,
skills and competency, assessment evidence, projects, progress, and roadmap
versions. Vector retrieval is shown for job descriptions, market-skill
evidence, learning resources, and their embeddings. Agents combine learner
state with retrieved evidence to produce competency profiles, gap reports,
resources, learning plans, roadmaps, projects, and progress views.

The update loop starts with new learner evidence or a relevant market change.
The system recalculates skill gaps, checks which roadmap sections are affected,
preserves completed work, generates a new roadmap version, stores it, and
notifies the learner. The diagram's stated principle is to update affected
sections rather than blindly rewrite the entire roadmap.

## Connections shown in the slides

- **Slides 1–3 and 9:** Student → Frontend → Backend / API → LangGraph
  Supervisor → specialist agents. The supervisor coordinates agent work; the
  backend is responsible for API validation, application logic, and data
  access.
- **Slides 2, 4, and 5:** The agent overview lays out Assessment, Market
  Intelligence, Skill Gap, Resource / RAG, and Dynamic Roadmap in that order.
  The detail slides show assessment and market signals feeding skill gaps,
  followed by resource retrieval, roadmap generation, and practical portfolio
  work.
- **Slides 2, 6, and 9:** The data layer and personalized outputs support the
  agent workflow. PostgreSQL holds structured state; the vector database
  supports semantic retrieval.
- **Slide 7:** Student evidence is associated with persistent learner state;
  job and resource data are searched semantically; agent reasoning combines
  state and retrieved evidence before returning personalized output.
- **Slides 6, 8, and 9:** New evidence or market changes lead to gap
  recalculation, impact checking, a new version containing affected changes,
  persistence, and learner notification.

The slides describe a logical target architecture, not a deployed system.
The arrows do not define network protocols, detailed agent APIs, database
schemas, or an authoritative source for live market data.

## First milestone: Roadmap Generator foundation

Start with a validated, version-aware input/output contract and offline
validation. This is the smallest useful seam between the future modules:

- Input captures the learner goal, self-reported skills and level, and daily
  study-time constraint. It can also carry an optional market snapshot with
  stable required-skill identifiers and assessment evidence references.
- Output represents ordered phases, skills, topics, prerequisites, estimates,
  and practical portfolio tasks. Optional stable market-skill, resource, and
  evidence references let the Market Intelligence, Assessment, and Resource /
  RAG modules provide provenance later.
- A roadmap identifier, version, prior-version reference, market snapshot
  reference, and change summary give the future update loop a place to record
  changes without changing the learning-plan shape.

This repository currently implements the schemas and goal-title normalization,
not market analysis, gap assessment, resource retrieval, or recommendation
generation. The diagram does not provide a skill catalogue, market-data source,
duration-estimation rules, or a method for producing reliable learning content.
Generating a plausible-looking roadmap without those inputs would misrepresent
market alignment. The actual generation algorithm should be added after the
team agrees on those dependencies and a pilot career goal.

## Confirmed requirements

- A student-facing frontend calls a Backend / API.
- The backend triggers a LangGraph Supervisor, which coordinates named agents.
- Market requirements and learner competency feed skill-gap analysis.
- Learning resources are retrieved through a Resource / RAG Agent.
- Dynamic roadmaps sequence prerequisites, adapt to competency and study time,
  and support versioned partial updates.
- PostgreSQL and a vector database have distinct structured-state and
  semantic-retrieval responsibilities.
- Practical projects and evidence are part of career readiness.

## Open decisions (not specified by the slides)

- Which career goal and skill catalogue should be the first supported pilot?
- Which job-market sources are approved, how often are they refreshed, and how
  will requirement quality and provenance be evaluated?
- Does “current skill level” mean one overall self-rating, per-skill ratings,
  assessment-derived competency, or a combination?
- What units and rules should determine phase and topic duration estimates?
- Which learning-resource sources are trusted, and what is the vector database
  and embedding strategy?
- How should roadmap progress be recorded, and what qualifies as completed work
  that must be preserved across versions?
- Which modules run synchronously in the initial API workflow, and what
  LangGraph state and retry behavior should be used?
- What database and migration approach will be selected when persistence is
  implemented?

## Scope boundaries

This foundation does not implement LangGraph, agent workflows, PostgreSQL,
vector storage, live market scraping, LLM calls, authentication, a frontend,
deployment, or roadmap generation from inferred market data.
