from datetime import UTC, datetime

from fastapi.testclient import TestClient

from agents import assessment, supervisor
from app import agent_api
from app.agent_schemas import CareerTrack, MarketProfile, MarketSkillRecord, TechnologyStatus
from app.main import app


def test_assessment_and_roadmap_api_workflow(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(assessment, "_REPORT_DB_PATH", tmp_path / "assessments.sqlite3")
    now = datetime.now(UTC)
    profile = MarketProfile(
        snapshot_id="test-market-snapshot",
        career_track=CareerTrack.WEB_DEVELOPMENT,
        collected_at=now,
        last_successful_collection_at=now,
        source_name="Test source",
        dataset_size=12,
        duplicate_postings_removed=0,
        freshness_status="current",
        skills=[
            MarketSkillRecord(
                skill_id="html-css",
                name="HTML/CSS",
                relevant_postings=12,
                postings_mentioning=6,
                demand_frequency_percent=50,
                independent_companies=4,
                required_mentions=3,
                preferred_mentions=1,
                experience_levels=["entry", "senior"],
                technology_status=TechnologyStatus.PRODUCTION_READY,
                verification="verified",
                confidence="low",
            )
        ],
    )
    monkeypatch.setattr(supervisor, "collect_market_profile", lambda _track: profile)
    monkeypatch.setattr(agent_api, "get_cached_market_profile", lambda _track: profile)
    client = TestClient(app)

    question_response = client.get(
        "/api/agents/assessment/web_development/questions"
    )
    assert question_response.status_code == 200
    questions = question_response.json()["questions"]
    answers = {question["question_id"]: "A" for question in questions}
    assessment_response = client.post(
        "/api/agents/assessment",
        json={
            "career_track": "web_development",
            "answers": answers,
            "market_snapshot_id": question_response.json()["market_snapshot_id"],
        },
    )
    assert assessment_response.status_code == 200

    roadmap_response = client.post(
        "/api/agents/roadmap",
        json={
            "assessment_id": assessment_response.json()["assessment_id"],
            "career_track": "web_development",
            "available_study_minutes_per_day": 60,
        },
    )

    assert roadmap_response.status_code == 200
    result = roadmap_response.json()
    assert result["roadmap"]["market_snapshot_id"] == "test-market-snapshot"
    assert result["assessment"]["assessment_id"] == assessment_response.json()["assessment_id"]
    assert result["roadmap"]["phases"][0]["skills"][0]["market_skill_id"] == "html-css"

    preflight = client.options(
        "/api/agents/assessment",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert preflight.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_market_refresh_endpoints_refresh_both_tracks_and_serve_latest(monkeypatch) -> None:
    now = datetime.now(UTC)
    web_profile = MarketProfile(
        snapshot_id="web-market-snapshot",
        career_track=CareerTrack.WEB_DEVELOPMENT,
        collected_at=now,
        last_successful_collection_at=now,
        source_name="Test source",
        dataset_size=2,
        duplicate_postings_removed=0,
        freshness_status="current",
    )
    ml_profile = web_profile.model_copy(
        update={
            "snapshot_id": "ml-market-snapshot",
            "career_track": CareerTrack.ML_AI_ENGINEERING,
        }
    )
    monkeypatch.setattr(agent_api, "refresh_cached_market_profile", lambda track: (
        web_profile if track == CareerTrack.WEB_DEVELOPMENT else ml_profile
    ))
    monkeypatch.setattr(
        agent_api,
        "refresh_all_market_profiles",
        lambda: ([web_profile, ml_profile], {}),
    )
    monkeypatch.setattr(
        agent_api,
        "get_cached_market_profile",
        lambda track: web_profile if track == CareerTrack.WEB_DEVELOPMENT else ml_profile,
    )
    client = TestClient(app)

    refresh_response = client.post("/api/agents/market/refresh-all")
    latest_response = client.get("/api/agents/market/ml_ai_engineering")

    assert refresh_response.status_code == 200
    assert len(refresh_response.json()["profiles"]) == 2
    assert latest_response.status_code == 200
    assert latest_response.json()["snapshot_id"] == "ml-market-snapshot"
