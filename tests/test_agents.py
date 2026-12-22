from datetime import UTC, datetime

import pytest

from agents import assessment, market_intelligence, supervisor
from app.agent_schemas import (
    CareerTrack,
    MarketProfile,
    MarketSkillRecord,
    TechnologyStatus,
)


def _web_answers() -> dict[str, str]:
    return {
        "html-css-q1": "A",
        "html-css-q2": "B",
        "javascript-q1": "A",
        "javascript-q2": "B",
        "react-q1": "A",
        "react-q2": "B",
        "rest-apis-q1": "A",
        "rest-apis-q2": "B",
        "git-q1": "A",
        "git-q2": "B",
    }


def _job(title: str, company: str, description: str, url: str) -> dict:
    return {
        "title": title,
        "company_name": company,
        "location": "Lahore, Pakistan",
        "description": description,
        "url": url,
        "created_at": datetime.now(UTC).timestamp(),
        "tags": [],
    }


def test_assessment_requires_every_answer_and_scores_per_skill(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(assessment, "_REPORT_DB_PATH", tmp_path / "assessments.sqlite3")
    questions = assessment.get_assessment_questions(CareerTrack.WEB_DEVELOPMENT)
    assert len(questions.questions) == 10
    with pytest.raises(ValueError, match="Answer every assessment question"):
        assessment.submit_assessment(
            assessment.AssessmentSubmission(
                career_track=CareerTrack.WEB_DEVELOPMENT,
                answers={},
            )
        )

    report = assessment.submit_assessment(
        assessment.AssessmentSubmission(
            career_track=CareerTrack.WEB_DEVELOPMENT,
            answers=_web_answers(),
        )
    )
    levels = {skill.skill_id: skill.assessed_level for skill in report.skills}

    assert levels["html-css"] == "advanced"
    assert levels["javascript"] == "beginner"
    assert all(skill.confidence < 0.5 for skill in report.skills)
    with assessment._REPORT_LOCK:
        assessment._REPORTS.clear()
    assert assessment.get_assessment_report(report.assessment_id) == report


def test_market_assessment_checks_demanded_skills_and_prerequisites() -> None:
    now = datetime.now(UTC)
    profile = MarketProfile(
        snapshot_id="market-snapshot",
        career_track=CareerTrack.WEB_DEVELOPMENT,
        collected_at=now,
        last_successful_collection_at=now,
        source_name="Pakistan job postings",
        dataset_size=3,
        duplicate_postings_removed=0,
        freshness_status="current",
        skills=[
            MarketSkillRecord(
                skill_id="react",
                name="React",
                relevant_postings=3,
                postings_mentioning=2,
                demand_frequency_percent=66.67,
                independent_companies=2,
                required_mentions=2,
                preferred_mentions=0,
                experience_levels=["entry"],
                technology_status=TechnologyStatus.UNVERIFIED,
                verification="unverified",
                confidence="low",
            )
        ],
    )

    questions = assessment.get_assessment_questions(
        CareerTrack.WEB_DEVELOPMENT,
        market_profile=profile,
    )
    assessed_ids = {question.skill_id for question in questions.questions}

    assert questions.market_snapshot_id == "market-snapshot"
    assert questions.market_skill_ids == ["react"]
    assert assessed_ids == {"html-css", "javascript", "react"}

    report = assessment.submit_assessment(
        assessment.AssessmentSubmission(
            career_track=CareerTrack.WEB_DEVELOPMENT,
            answers={question.question_id: "A" for question in questions.questions},
            market_snapshot_id=questions.market_snapshot_id,
        ),
        market_profile=profile,
    )
    assert report.market_snapshot_id == profile.snapshot_id
    assert {skill.skill_id for skill in report.skills} == assessed_ids

    with pytest.raises(ValueError, match="Market requirements changed"):
        assessment.submit_assessment(
            assessment.AssessmentSubmission(
                career_track=CareerTrack.WEB_DEVELOPMENT,
                answers={question.question_id: "A" for question in questions.questions},
                market_snapshot_id="stale-snapshot",
            ),
            market_profile=profile,
        )


def test_market_profile_deduplicates_and_counts_only_sample_evidence(monkeypatch) -> None:
    jobs = [
        _job(
            "Frontend Engineer",
            "Company One",
            "Required: JavaScript and React. HTML and CSS are a plus.",
            "https://example.test/jobs/one",
        ),
        _job(
            "React Developer",
            "Company Two",
            "React is preferred. Experience with JavaScript is required.",
            "https://example.test/jobs/two",
        ),
        _job(
            "Software Engineer",
            "Company Three",
            "React is required. JavaScript is preferred.",
            "https://example.test/jobs/three",
        ),
        _job(
            "Frontend Engineer",
            "Company One",
            "Required: JavaScript and React.",
            "https://example.test/jobs/one",
        ),
        _job(
            "Account Executive",
            "Company Four",
            "Sales, React CRM, and JavaScript reporting.",
            "https://example.test/jobs/sales",
        ),
    ]
    monkeypatch.setattr(
        market_intelligence,
        "search_pakistan_job_urls",
        lambda _track: ([], "not configured"),
    )
    monkeypatch.setattr(
        market_intelligence,
        "search_apish_job_results",
        lambda _track: ([], "API.SH Bayt not configured"),
    )
    monkeypatch.setattr(
        market_intelligence,
        "search_apify_job_results",
        lambda _track: ([], "Apify not configured"),
    )
    monkeypatch.setattr(
        market_intelligence,
        "search_langsearch_job_results",
        lambda _track: ([], "LangSearch not configured"),
    )
    monkeypatch.setattr(
        market_intelligence,
        "scrape_pakistan_jobs",
        lambda _track, extra_urls: (jobs, 0),
    )
    monkeypatch.setattr(
        market_intelligence,
        "search_latest_videos",
        lambda _track: ([], "not configured"),
    )

    profile = market_intelligence.collect_market_profile(CareerTrack.WEB_DEVELOPMENT)
    react = next(skill for skill in profile.skills if skill.skill_id == "react")

    assert profile.dataset_size == 3
    assert profile.duplicate_postings_removed == 1
    assert react.postings_mentioning == 3
    assert react.relevant_postings == 3
    assert react.demand_frequency_percent == 100
    assert react.independent_companies == 3
    assert react.required_mentions == 2
    assert react.preferred_mentions == 1
    assert react.verification == "unverified"
    assert all(posting.source_url.startswith("https://") for posting in profile.sample_postings)


def test_react_extraction_does_not_count_the_ordinary_verb() -> None:
    react_skill = next(
        skill
        for skill in market_intelligence.SKILLS[CareerTrack.WEB_DEVELOPMENT]
        if skill["id"] == "react"
    )

    assert not market_intelligence._skill_matches(
        "We react to customer requests quickly.",
        react_skill,
    )
    assert market_intelligence._skill_matches(
        "Build components with React and React.js.",
        react_skill,
    )


def test_ai_model_training_role_is_not_counted_as_web_development() -> None:
    taxonomy = market_intelligence.SKILLS[CareerTrack.WEB_DEVELOPMENT]
    matches = [
        skill for skill in taxonomy if skill["id"] in {"typescript", "git", "docker"}
    ]

    assert not market_intelligence._is_relevant(
        "Sr. Software Engineer, AI Model Training",
        CareerTrack.WEB_DEVELOPMENT,
        matches,
    )


def test_no_required_job_data_rejects_an_ungrounded_roadmap(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setattr(assessment, "_REPORT_DB_PATH", tmp_path / "assessments.sqlite3")
    report = assessment.submit_assessment(
        assessment.AssessmentSubmission(
            career_track=CareerTrack.WEB_DEVELOPMENT,
            answers=_web_answers(),
        )
    )
    now = datetime.now(UTC)
    profile = MarketProfile(
        snapshot_id="no-jobs",
        career_track=CareerTrack.WEB_DEVELOPMENT,
        collected_at=now,
        last_successful_collection_at=now,
        source_name="Test source",
        dataset_size=0,
        duplicate_postings_removed=0,
        freshness_status="current",
        skills=[
            MarketSkillRecord(
                skill_id=skill["id"],
                name=skill["name"],
                relevant_postings=0,
                postings_mentioning=0,
                demand_frequency_percent=0,
                independent_companies=0,
                required_mentions=0,
                preferred_mentions=0,
                experience_levels=[],
                technology_status=TechnologyStatus.UNVERIFIED,
                verification="unverified",
                confidence="very_low",
            )
            for skill in market_intelligence.SKILLS[CareerTrack.WEB_DEVELOPMENT]
        ],
    )
    with pytest.raises(
        supervisor.RoadmapAgentError,
        match="No explicit required skills",
    ):
        supervisor.build_market_aligned_roadmap(
            CareerTrack.WEB_DEVELOPMENT,
            report,
            60,
            market_profile=profile,
        )


def test_supervisor_prioritizes_required_skills_and_assessed_gaps(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(assessment, "_REPORT_DB_PATH", tmp_path / "assessments.sqlite3")
    report = assessment.submit_assessment(
        assessment.AssessmentSubmission(
            career_track=CareerTrack.WEB_DEVELOPMENT,
            answers=_web_answers(),
        )
    )
    now = datetime.now(UTC)

    def market_skill(
        skill_id: str,
        name: str,
        frequency: float,
        required_mentions: int,
    ):
        return MarketSkillRecord(
            skill_id=skill_id,
            name=name,
            relevant_postings=20,
            postings_mentioning=int(frequency / 5),
            demand_frequency_percent=frequency,
            independent_companies=0,
            required_mentions=required_mentions,
            preferred_mentions=1,
            experience_levels=["entry", "senior"],
            technology_status=TechnologyStatus.UNVERIFIED,
            verification="unverified",
            confidence="medium",
        )

    profile = MarketProfile(
        snapshot_id="live-snapshot",
        career_track=CareerTrack.WEB_DEVELOPMENT,
        collected_at=now,
        last_successful_collection_at=now,
        source_name="Test source",
        dataset_size=20,
        duplicate_postings_removed=0,
        freshness_status="current",
        skills=[
            market_skill("html-css", "HTML/CSS", 75, 1),
            market_skill("javascript", "JavaScript", 50, 3),
            market_skill("react", "React", 25, 2),
        ],
    )
    monkeypatch.setattr(supervisor, "collect_market_profile", lambda _track: profile)

    result = supervisor.build_market_aligned_roadmap(
        CareerTrack.WEB_DEVELOPMENT,
        report,
        60,
    )

    assert result.prioritized_skills[0] == "JavaScript"
    assert result.roadmap.market_snapshot_id == "live-snapshot"
    assert result.roadmap.assessment_evidence_ids == [str(report.assessment_id)]
    assert result.roadmap.version == 1
    assert all(phase.estimated_duration_days > 0 for phase in result.roadmap.phases)
    assert result.roadmap.phases[0].skills[0].topics == [
        "Audit keyboard navigation and browser rendering with developer tools"
    ]


def test_ml_roadmap_places_python_and_api_prerequisites_before_rag(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setattr(assessment, "_REPORT_DB_PATH", tmp_path / "assessments.sqlite3")
    questions = assessment.get_assessment_questions(CareerTrack.ML_AI_ENGINEERING)
    report = assessment.submit_assessment(
        assessment.AssessmentSubmission(
            career_track=CareerTrack.ML_AI_ENGINEERING,
            answers={question.question_id: "A" for question in questions.questions},
        )
    )
    now = datetime.now(UTC)
    profile = MarketProfile(
        snapshot_id="rag-market",
        career_track=CareerTrack.ML_AI_ENGINEERING,
        collected_at=now,
        last_successful_collection_at=now,
        source_name="Test source",
        dataset_size=1,
        duplicate_postings_removed=0,
        freshness_status="current",
        skills=[
            MarketSkillRecord(
                skill_id="llm-rag",
                name="LLMs and RAG",
                relevant_postings=1,
                postings_mentioning=1,
                demand_frequency_percent=100,
                independent_companies=1,
                required_mentions=1,
                preferred_mentions=0,
                experience_levels=["entry"],
                technology_status=TechnologyStatus.UNVERIFIED,
                verification="unverified",
                confidence="low",
                learning_topics=["Grounded retrieval and citation"],
            )
        ],
    )

    result = supervisor.build_market_aligned_roadmap(
        CareerTrack.ML_AI_ENGINEERING,
        report,
        60,
        market_profile=profile,
    )

    phases = result.roadmap.phases
    assert [
        [skill.skill_id for skill in phase.skills]
        for phase in phases
    ] == [["python"], ["rest-apis"], ["llm-rag"]]
    assert phases[0].skills[0].prerequisites == []
    assert phases[1].skills[0].prerequisites == ["python"]
    assert phases[2].skills[0].prerequisites == ["python", "rest-apis"]
    assert phases[2].skills[0].topics[0] == "Grounded retrieval and citation"


def test_supervisor_rejects_mismatched_career_track(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(assessment, "_REPORT_DB_PATH", tmp_path / "assessments.sqlite3")
    report = assessment.submit_assessment(
        assessment.AssessmentSubmission(
            career_track=CareerTrack.WEB_DEVELOPMENT,
            answers=_web_answers(),
        )
    )

    with pytest.raises(supervisor.RoadmapAgentError, match="does not match"):
        supervisor.build_market_aligned_roadmap(
            CareerTrack.ML_AI_ENGINEERING,
            report,
            60,
        )
