export function getMarketRequirementView(profile, datasetSkills = null) {
  const learningTopicsBySkill = new Map(
    (profile?.skills || []).map((skill) => [skill.skill_id, skill.learning_topics || []]),
  );
  const skills = Array.isArray(datasetSkills)
    ? datasetSkills.map((skill) => ({
      skill_id: skill.id,
      name: skill.name,
      required_mentions: skill.mandatory_jobs,
      preferred_mentions: skill.preferred_jobs,
      alternative_mentions: skill.alternative_jobs,
      learning_topics: learningTopicsBySkill.get(skill.id) || [],
    }))
    : profile?.skills || [];
  const requiredSkills = skills
    .filter((skill) => skill.required_mentions > 0)
    .sort((left, right) => (
      right.required_mentions - left.required_mentions
      || left.name.localeCompare(right.name)
    ));
  const preferredSkills = skills
    .filter((skill) => skill.preferred_mentions > 0)
    .sort((left, right) => (
      right.preferred_mentions - left.preferred_mentions
      || left.name.localeCompare(right.name)
    ));
  const alternativeSkills = skills
    .filter((skill) => skill.alternative_mentions > 0)
    .sort((left, right) => (
      right.alternative_mentions - left.alternative_mentions
      || left.name.localeCompare(right.name)
    ));

  const postings = (profile?.sample_postings || [])
    .map((job) => ({
      title: job.title,
      company: job.company,
      location: job.location,
      source_provider: job.source_provider,
      source_url: job.source_url,
      required_skills: Array.isArray(job.required_skills)
        ? [...new Set(
          job.required_skills
            .filter((skill) => typeof skill === "string")
            .map((skill) => skill.trim())
            .filter(Boolean),
        )]
        : [],
      preferred_skills: Array.isArray(job.preferred_skills)
        ? [...new Set(
          job.preferred_skills
            .filter((skill) => typeof skill === "string")
            .map((skill) => skill.trim())
            .filter(Boolean),
        )]
        : [],
      alternative_skills: Array.isArray(job.alternative_skills)
        ? [...new Set(
          job.alternative_skills
            .filter((skill) => typeof skill === "string")
            .map((skill) => skill.trim())
            .filter(Boolean),
        )]
        : [],
    }))
    .filter((job) => (
      job.required_skills.length > 0
      || job.preferred_skills.length > 0
      || job.alternative_skills.length > 0
    ));

  const transcriptTopics = requiredSkills
    .filter((skill) => skill.learning_topics?.length > 0)
    .map((skill) => ({
      skillId: skill.skill_id,
      skillName: skill.name,
      topics: skill.learning_topics,
    }));

  return {
    postings,
    requiredSkills,
    preferredSkills,
    alternativeSkills,
    transcriptTopics,
  };
}
