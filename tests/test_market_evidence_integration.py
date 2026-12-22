import json
from urllib.parse import parse_qs, urlparse

from agents import assessment, market_intelligence, supervisor
from app.agent_schemas import (
    CareerTrack,
    EvidenceCategory,
    EvidenceRecord,
    LearningModule,
    MarketProfile,
    MarketSkillRecord,
    Reliability,
    TranscriptCitation,
    TranscriptClaim,
    TranscriptSkillMatch,
    TechnologyStatus,
    YouTubeVideo,
)
from services.market import apify_jobs, langsearch, youtube_transcripts
from services.market.youtube_captions import CaptionDocument, CaptionSourceError


def test_langsearch_parser_keeps_full_text_and_source_url() -> None:
    records = langsearch._result_records(
        {
            "data": {
                "webPages": {
                    "value": [
                        {
                            "name": "Frontend Developer at Acme",
                            "url": "https://jobs.example.test/frontend",
                            "text": "Requirements: React and JavaScript.",
                            "datePublished": "2026-06-01T10:00:00Z",
                        },
                        {
                            "name": "Not secure",
                            "url": "http://example.test/jobs",
                            "text": "Requirements: Python.",
                        },
                    ]
                }
            }
        }
    )

    assert records == [
        {
            "title": "Frontend Developer at Acme",
            "url": "https://jobs.example.test/frontend",
            "text": "Requirements: React and JavaScript.",
            "published_at": "2026-06-01T10:00:00Z",
        }
    ]


def test_requirement_extraction_keeps_required_section_and_drops_responsibilities() -> None:
    description = (
        "Required Qualifications: Python, PyTorch, and SQL. "
        "Responsibilities: Use Docker to deploy services and support users."
    )
    requirements = market_intelligence._extract_requirements_text(description)
    python_skill = next(
        skill
        for skill in market_intelligence.SKILLS[CareerTrack.ML_AI_ENGINEERING]
        if skill["id"] == "python"
    )
    docker_skill = next(
        skill
        for skill in market_intelligence.SKILLS[CareerTrack.ML_AI_ENGINEERING]
        if skill["id"] == "docker"
    )

    assert "Python, PyTorch, and SQL." in requirements
    assert "Responsibilities" not in requirements
    assert "Docker" not in requirements
    assert market_intelligence._classify_job_skill(
        description,
        requirements,
        python_skill,
    ) == "required"
    assert market_intelligence._classify_job_skill(
        description,
        requirements,
        docker_skill,
    ) == "unspecified"


def test_requirement_extraction_ignores_empty_requirement_heading() -> None:
    assert market_intelligence._extract_requirements_text(
        "Required Qualifications: . Responsibilities: Build services."
    ) == ""


def test_apify_search_is_capped_and_uses_authorization_header(monkeypatch) -> None:
    captured = {}
    payload = json.dumps(
        [
            {
                "organicResults": [
                    {
                        "title": "Frontend Developer",
                        "url": "https://jobs.example.test/frontend",
                        "description": "Requirements include React.",
                    }
                ]
            }
        ]
    ).encode()

    class FakeResponse:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def read(self, _limit):
            return payload

    def fake_urlopen(request, timeout):
        captured["request"] = request
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setenv("APIFY_API_TOKEN", "test-token")
    monkeypatch.setattr(apify_jobs, "urlopen", fake_urlopen)

    records, status = apify_jobs.search_pakistan_job_results(
        CareerTrack.WEB_DEVELOPMENT
    )

    request = captured["request"]
    query = parse_qs(urlparse(request.full_url).query)
    body = json.loads(request.data)
    assert captured["timeout"] == 70
    assert request.get_header("Authorization") == "Bearer test-token"
    assert "test-token" not in request.full_url
    assert query["maxTotalChargeUsd"] == ["0.5"]
    assert body["countryCode"] == "pk"
    assert body["maxPagesPerQuery"] == 1
    assert records[0]["url"] == "https://jobs.example.test/frontend"
    assert "1 source-backed results" in status


def test_transcript_topics_are_track_specific_and_unavailable_captions_are_explicit(
    monkeypatch,
) -> None:
    def no_public_captions(video_id):
        from services.market.youtube_captions import CaptionSourceError
        raise CaptionSourceError("No owner-authorized captions")

    monkeypatch.setattr("services.market.youtube_transcripts.fetch_public_captions", no_public_captions)
    video = YouTubeVideo(
        video_id="abcdefghijk",
        title="Web development roadmap",
        channel="Example Channel",
        url="https://www.youtube.com/watch?v=abcdefghijk",
    )
    citation = TranscriptCitation(
        start_seconds=1,
        end_seconds=4,
        quote="React component state",
    )
    module = LearningModule(
        module_id="46d82b4e-71e2-4c28-9ce9-965e353127dc",
        career_track=CareerTrack.WEB_DEVELOPMENT,
        video_id=video.video_id,
        video_title=video.title,
        video_url=video.url,
        skills_taught=[
            TranscriptSkillMatch(skill_id="react", evidence=[citation])
        ],
        main_topics=[
            TranscriptClaim(text="React components", evidence=[citation])
        ],
    )
    monkeypatch.setattr(youtube_transcripts, "get_transcript", lambda *_: None)
    monkeypatch.setattr(youtube_transcripts, "get_any_transcript", lambda *_: None)
    monkeypatch.setattr(youtube_transcripts, "save_status", lambda *_, **__: None)
    monkeypatch.setattr(youtube_transcripts, "save_transcript", lambda *_, **__: None)
    monkeypatch.setattr(
        youtube_transcripts,
        "fetch_authorized_captions",
        lambda _video_id: CaptionDocument(
            language="en",
            segments=[
                {
                    "start_seconds": 1,
                    "end_seconds": 4,
                    "text": "React component state",
                }
            ],
        ),
    )
    monkeypatch.setattr(
        youtube_transcripts,
        "extract_learning_module",
        lambda *_: module,
    )
    monkeypatch.setattr(
        youtube_transcripts,
        "save_learning_modules",
        lambda *_: None,
    )

    enriched, topics_by_skill, status = youtube_transcripts.enrich_video_transcripts(
        [video],
        [{"id": "react"}],
        track=CareerTrack.WEB_DEVELOPMENT,
    )

    assert enriched[0].transcript_status == "available"
    assert enriched[0].transcript_topics_by_skill == {"react": ["React components"]}
    assert topics_by_skill == {"react": ["React components"]}
    assert status == "1/1 recent videos have captions; 1 produced learning topics"

    def no_captions(_video_id):
        raise CaptionSourceError("No owner-authorized captions")

    monkeypatch.setattr(youtube_transcripts, "fetch_authorized_captions", no_captions)
    unavailable, no_topics, unavailable_status = (
        youtube_transcripts.enrich_video_transcripts(
            [video],
            [{"id": "react"}],
            track=CareerTrack.WEB_DEVELOPMENT,
        )
    )

    assert unavailable[0].transcript_status == "unavailable"
    assert "owner-authorized" in unavailable[0].transcript_error
    assert unavailable[0].transcript_topics == []
    assert no_topics == {}
    assert unavailable_status == "0/1 recent videos have captions; 0 produced learning topics"


def test_search_job_text_and_caption_topics_flow_into_market_profile(
    monkeypatch,
) -> None:
    search_results = [
        {
            "title": "Frontend Developer at Acme",
            "url": "https://jobs.example.test/acme",
            "text": "Requirements: JavaScript and React are required. Apply now.",
            "published_at": None,
        },
        {
            "title": "React Developer at Beta Labs",
            "url": "https://jobs.example.test/beta",
            "text": "Requirements: React and JavaScript are required. Apply now.",
            "published_at": None,
        },
    ]
    video = YouTubeVideo(
        video_id="abcdefghijk",
        title="React skills roadmap",
        channel="Example Channel",
        url="https://www.youtube.com/watch?v=abcdefghijk",
    )
    enriched_video = video.model_copy(
        update={
            "transcript_status": "available",
            "transcript_language": "English",
            "transcript_skill_ids": ["react"],
            "transcript_topics": ["React hooks and state"],
            "transcript_topics_by_skill": {
                "react": ["React hooks and state"]
            },
        }
    )
    monkeypatch.setattr(
        market_intelligence,
        "search_pakistan_job_urls",
        lambda _track: ([], "RapidAPI not configured"),
    )
    monkeypatch.setattr(
        market_intelligence,
        "search_apify_job_results",
        lambda _track: ([], "Apify not configured"),
    )
    monkeypatch.setattr(
        market_intelligence,
        "search_langsearch_job_results",
        lambda _track: (search_results, "LangSearch returned 2 source-backed results"),
    )
    monkeypatch.setattr(
        market_intelligence,
        "search_apish_job_results",
        lambda _track: ([], "API.SH Bayt not configured"),
    )
    monkeypatch.setattr(
        market_intelligence,
        "scrape_pakistan_jobs",
        lambda _track, extra_urls: ([], 0),
    )
    monkeypatch.setattr(
        market_intelligence,
        "search_latest_videos",
        lambda _track: ([video], "YouTube refreshed"),
    )
    monkeypatch.setattr(
        market_intelligence,
        "enrich_video_transcripts",
        lambda _videos, _skills, **_kwargs: (
            [enriched_video],
            {"react": ["React hooks and state"]},
            "1/1 recent videos have captions; 1 produced learning topics",
        ),
    )

    profile = market_intelligence.collect_market_profile(
        CareerTrack.WEB_DEVELOPMENT
    )
    react = next(skill for skill in profile.skills if skill.skill_id == "react")

    assert profile.dataset_size == 2
    assert profile.transcript_status == "1/1 recent videos have captions; 1 produced learning topics"
    assert react.postings_mentioning == 2
    assert react.learning_topics == ["React hooks and state"]
    assert any(
        evidence.category == EvidenceCategory.YOUTUBE_TRANSCRIPT
        for evidence in react.evidence
    )
    assert all(
        "React" in posting.requirements_text
        for posting in profile.sample_postings
    )
    assert all(
        posting.source_provider == "LangSearch"
        for posting in profile.sample_postings
    )
    assert all(
        evidence.reliability == Reliability.UNASSESSED
        for evidence in react.evidence
        if evidence.category == EvidenceCategory.JOB_POSTING
    )


def test_detailed_bayt_results_flow_into_market_postings(monkeypatch) -> None:
    from datetime import UTC, datetime

    bayt_result = {
        "title": "Frontend Developer",
        "company": "Example Software",
        "location": "Lahore, Pakistan",
        "url": "https://www.bayt.com/en/pakistan/jobs/frontend-123/",
        "published_at": datetime.now(UTC).isoformat(),
        "text": "Requirements: JavaScript and React are required.",
        "detailed": True,
        "expired": False,
    }
    monkeypatch.setattr(
        market_intelligence,
        "search_pakistan_job_urls",
        lambda _track: ([], "RapidAPI not configured"),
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
        "search_apish_job_results",
        lambda _track: ([bayt_result], "API.SH Bayt returned 1 posting"),
    )
    monkeypatch.setattr(
        market_intelligence,
        "scrape_pakistan_jobs",
        lambda _track, extra_urls: ([], 0),
    )
    monkeypatch.setattr(
        market_intelligence,
        "search_latest_videos",
        lambda _track: ([], "YouTube not configured"),
    )
    monkeypatch.setattr(
        market_intelligence,
        "enrich_video_transcripts",
        lambda videos, _skills, **_kwargs: (videos, {}, "No videos to enrich"),
    )
    profile = market_intelligence.collect_market_profile(
        CareerTrack.WEB_DEVELOPMENT
    )
    posting = profile.sample_postings[0]
    react = next(skill for skill in profile.skills if skill.skill_id == "react")

    assert profile.source_name == "Bayt via API.SH"
    assert posting.source_provider == "Bayt via API.SH"
    assert posting.company == "Example Software"
    assert posting.required_skills == ["JavaScript", "React"]
    assert react.postings_mentioning == 1
    assert any(
        evidence.reliability == Reliability.PRIMARY
        for evidence in react.evidence
        if evidence.category == EvidenceCategory.JOB_POSTING
    )


def test_roadmap_sequences_prerequisites_and_uses_caption_topics(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setattr(
        assessment,
        "_REPORT_DB_PATH",
        tmp_path / "assessments.sqlite3",
    )
    questions = assessment.get_assessment_questions(CareerTrack.WEB_DEVELOPMENT)
    report = assessment.submit_assessment(
        assessment.AssessmentSubmission(
            career_track=CareerTrack.WEB_DEVELOPMENT,
            answers={question.question_id: "A" for question in questions.questions},
        )
    )
    from datetime import UTC, datetime

    now = datetime.now(UTC)
    profile = MarketProfile(
        snapshot_id="transcript-market",
        career_track=CareerTrack.WEB_DEVELOPMENT,
        collected_at=now,
        last_successful_collection_at=now,
        source_name="LangSearch",
        dataset_size=3,
        duplicate_postings_removed=0,
        freshness_status="current",
        skills=[
            MarketSkillRecord(
                skill_id="react",
                name="React",
                relevant_postings=3,
                postings_mentioning=3,
                demand_frequency_percent=100,
                independent_companies=3,
                required_mentions=3,
                preferred_mentions=0,
                experience_levels=["entry"],
                technology_status=TechnologyStatus.UNVERIFIED,
                verification="unverified",
                confidence="low",
                evidence=[
                    EvidenceRecord(
                        title="Frontend Developer at Example",
                        url="https://jobs.example.test/frontend",
                        category=EvidenceCategory.JOB_POSTING,
                        retrieved_at=now,
                        extracted_information="React experience is required.",
                        associated_skills=["React"],
                        reliability=Reliability.PRIMARY,
                    )
                ],
                learning_topics=["React hooks and state"],
            )
        ],
    )

    result = supervisor.build_market_aligned_roadmap(
        CareerTrack.WEB_DEVELOPMENT,
        report,
        60,
        market_profile=profile,
    )

    phases = result.roadmap.phases
    assert [
        [skill.skill_id for skill in phase.skills]
        for phase in phases
    ] == [["html-css"], ["javascript"], ["react"]]

    html_css = phases[0].skills[0]
    javascript = phases[1].skills[0]
    react = phases[2].skills[0]
    assert html_css.prerequisites == []
    assert javascript.prerequisites == ["html-css"]
    assert react.prerequisites == ["javascript", "html-css"]
    assert react.topics[0] == "React hooks and state"
    assert all(
        "Employer requirement" not in topic
        for phase in phases
        for skill in phase.skills
        for topic in skill.topics
    )
    assert "Caption-derived topics are included" in result.prioritization_note
