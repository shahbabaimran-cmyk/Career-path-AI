import assert from "node:assert/strict";
import test from "node:test";

import { getMarketRequirementView } from "../src/features/market-intelligence/marketRequirements.js";

test("market page data contains only explicitly required skills and their transcript topics", () => {
  const view = getMarketRequirementView({
    skills: [
      {
        skill_id: "python",
        name: "Python",
        required_mentions: 2,
        learning_topics: ["Python model evaluation"],
      },
      {
        skill_id: "docker",
        name: "Docker",
        required_mentions: 0,
        preferred_mentions: 1,
        alternative_mentions: 0,
        learning_topics: ["Docker container basics"],
      },
      {
        skill_id: "aws",
        name: "AWS",
        required_mentions: 0,
        preferred_mentions: 0,
        alternative_mentions: 1,
        learning_topics: [],
      },
    ],
    sample_postings: [
      {
        title: "ML Engineer",
        company: "Example AI",
        location: "Lahore",
        source_provider: "Bayt",
        source_url: "https://jobs.example.test/ml",
        required_skills: ["Python"],
        preferred_skills: ["Docker"],
        alternative_skills: ["AWS"],
        requirements_text: "Required qualifications: production Python.",
      },
      {
        title: "Optional mention only",
        source_url: "https://jobs.example.test/optional",
        required_skills: [],
        preferred_skills: [],
        alternative_skills: [],
        requirements_text: "",
      },
    ],
  });

  assert.deepEqual(view.requiredSkills.map((skill) => skill.skill_id), ["python"]);
  assert.deepEqual(view.preferredSkills.map((skill) => skill.skill_id), ["docker"]);
  assert.deepEqual(view.alternativeSkills.map((skill) => skill.skill_id), ["aws"]);
  assert.deepEqual(view.postings.map((job) => job.title), ["ML Engineer"]);
  assert.deepEqual(view.postings[0].required_skills, ["Python"]);
  assert.deepEqual(view.postings[0].preferred_skills, ["Docker"]);
  assert.deepEqual(view.postings[0].alternative_skills, ["AWS"]);
  assert.equal("requirements_text" in view.postings[0], false);
  assert.deepEqual(view.transcriptTopics, [
    {
      skillId: "python",
      skillName: "Python",
      topics: ["Python model evaluation"],
    },
  ]);
});

test("market page omits punctuation-only requirement excerpts from cached data", () => {
  const view = getMarketRequirementView({
    skills: [],
    sample_postings: [
      {
        title: "Empty requirements",
        source_url: "https://jobs.example.test/empty",
        required_skills: [],
        requirements_text: ".",
      },
    ],
  });

  assert.deepEqual(view.postings, []);
});

test("market page prefers complete dataset taxonomy and keeps alternatives separate", () => {
  const view = getMarketRequirementView(
    {
      skills: [
        {
          skill_id: "react",
          name: "React",
          required_mentions: 1,
          learning_topics: ["React hooks"],
        },
      ],
      sample_postings: [
        {
          title: "Frontend Engineer",
          source_url: "https://jobs.example.test/frontend",
          required_skills: ["React"],
          preferred_skills: ["Docker"],
          alternative_skills: ["JavaScript", "TypeScript"],
        },
      ],
    },
    [
      {
        id: "react",
        name: "React",
        mandatory_jobs: 2,
        preferred_jobs: 0,
        alternative_jobs: 0,
      },
      {
        id: "docker",
        name: "Docker",
        mandatory_jobs: 0,
        preferred_jobs: 1,
        alternative_jobs: 0,
      },
      {
        id: "javascript",
        name: "JavaScript",
        mandatory_jobs: 0,
        preferred_jobs: 0,
        alternative_jobs: 1,
      },
    ],
  );

  assert.deepEqual(view.requiredSkills.map((skill) => skill.name), ["React"]);
  assert.deepEqual(view.preferredSkills.map((skill) => skill.name), ["Docker"]);
  assert.deepEqual(view.alternativeSkills.map((skill) => skill.name), ["JavaScript"]);
  assert.deepEqual(view.transcriptTopics[0].topics, ["React hooks"]);
});
