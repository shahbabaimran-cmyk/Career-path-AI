from datetime import UTC, datetime

from fastapi.testclient import TestClient

from app import agent_api
from app.agent_schemas import CareerTrack
from app.main import app
from services.market import market_dataset
from services.market import cache as market_cache
from services.market.market_profile_adapter import market_profile_from_dataset


def test_skill_extraction_uses_requirement_evidence_and_separates_preferred() -> None:
    description = (
        "Build and maintain a web application with a small product team. "
        "Required Qualifications: Strong JavaScript knowledge and experience "
        "with React. Preferred Skills: Experience with Next.js is a plus. "
        "Responsibilities: Use Docker and PostgreSQL to deploy the service."
    )

    evidence = market_dataset.extract_skill_evidence(
        CareerTrack.WEB_DEVELOPMENT,
        description,
    )

    assert {
        (item["skill_name"], item["requirement_type"])
        for item in evidence
    } == {
        ("JavaScript", "mandatory"),
        ("React", "mandatory"),
        ("Next.js", "preferred"),
    }
    assert all(item["evidence"] in description for item in evidence)
    assert all(item["original_mention"] in item["evidence"] for item in evidence)


def test_skill_extraction_fallback_requires_explicit_qualification_language() -> None:
    description = (
        "Candidates must have Python experience and strong PyTorch skills. "
        "The team uses Docker and PostgreSQL in production."
    )

    evidence = market_dataset.extract_skill_evidence(
        CareerTrack.ML_AI_ENGINEERING,
        description,
    )

    assert {
        item["skill_name"]
        for item in evidence
    } == {"Python", "PyTorch"}
    assert all(item["requirement_type"] == "mandatory" for item in evidence)


def test_requirement_headings_without_colons_are_preserved() -> None:
    description = (
        "Role summary.\n"
        "Required Qualifications\n"
        "Strong Python and PyTorch experience.\n"
        "Preferred Qualifications\n"
        "Experience with TensorFlow is a plus.\n"
    )

    evidence = market_dataset.extract_skill_evidence(
        CareerTrack.ML_AI_ENGINEERING,
        description,
    )

    assert {
        (item["skill_name"], item["requirement_type"])
        for item in evidence
    } == {
        ("Python", "mandatory"),
        ("PyTorch", "mandatory"),
        ("TensorFlow", "preferred"),
    }


def test_skill_options_are_not_misreported_as_mandatory_or_preferred() -> None:
    description = (
        "Required Qualifications\n"
        "Experience with at least one major cloud platform: AWS, Azure, or Google Cloud. "
        "Frameworks: PyTorch (primary), plus TensorFlow or JAX. "
        "Experience with LangChain/LangGraph or equivalent. "
        "Experience with experiment tracking and model lifecycle tooling "
        "(MLflow, Weights & Biases)."
    )

    evidence = market_dataset.extract_skill_evidence(
        CareerTrack.ML_AI_ENGINEERING,
        description,
    )

    assert {
        (item["skill_name"], item["requirement_type"])
        for item in evidence
    } == {
        ("AWS", "alternative"),
        ("Azure", "alternative"),
        ("Google Cloud", "alternative"),
        ("PyTorch", "mandatory"),
        ("TensorFlow", "alternative"),
        ("LangChain", "alternative"),
        ("MLflow", "alternative"),
    }
    assert all(item["evidence"] in description for item in evidence)


def test_alternative_chain_does_not_absorb_preceding_required_skills() -> None:
    evidence = market_dataset.extract_skill_evidence(
        CareerTrack.WEB_DEVELOPMENT,
        "Required Qualifications: Strong experience with React.js, "
        "TypeScript/JavaScript, HTML5, and CSS3.",
    )

    assert {
        (item["skill_name"], item["requirement_type"])
        for item in evidence
    } == {
        ("React", "mandatory"),
        ("TypeScript", "alternative"),
        ("JavaScript", "alternative"),
        ("HTML", "mandatory"),
        ("CSS", "mandatory"),
    }


def test_responsibilities_mentions_are_not_counted_without_requirement_context() -> None:
    description = (
        "This is a full-stack web application role. "
        "Responsibilities: Build interfaces with React and services using Node.js. "
        "Qualifications: Strong JavaScript experience."
    )

    evidence = market_dataset.extract_skill_evidence(
        CareerTrack.WEB_DEVELOPMENT,
        description,
    )

    assert [item["skill_name"] for item in evidence] == ["JavaScript"]


def test_requirement_word_inside_responsibilities_is_not_treated_as_a_heading() -> None:
    description = (
        "Responsibilities: Monitor APIs and model performance based on operational "
        "requirements. No separate qualification section was provided."
    )

    assert market_dataset._requirement_segments(description) == []


def test_ai_tool_governance_role_is_not_an_ml_engineering_job() -> None:
    description = (
        "Manage company AI accounts, subscriptions, tokens, usage dashboards, "
        "policies, and user permissions. Recommend AI models and train employees "
        "to use approved tools."
    )

    assert not market_dataset._is_relevant(
        CareerTrack.ML_AI_ENGINEERING,
        "AI Operations & Governance Manager",
        description,
    )


def test_ml_ops_and_computer_vision_engineering_work_are_in_scope() -> None:
    assert market_dataset._is_relevant(
        CareerTrack.ML_AI_ENGINEERING,
        "MLOps Engineer",
        "Monitor production ML solutions and model performance. Coordinate model "
        "retraining, validation, and deployment.",
    )
    assert market_dataset._is_relevant(
        CareerTrack.ML_AI_ENGINEERING,
        "Computer Vision Engineer",
        "Design, train, fine-tune, and evaluate deep learning models for object "
        "detection and segmentation.",
    )


def test_missing_documentation_search_does_not_mark_skills_verified(monkeypatch) -> None:
    monkeypatch.setattr(
        market_dataset,
        "search_skill_documentation",
        lambda _name, _track: ([], "not configured: LANGSEARCH_API_KEY is missing"),
    )

    verification = market_dataset.verify_skill(
        {"id": "python", "name": "Python", "category": "language"},
        CareerTrack.ML_AI_ENGINEERING,
    )

    assert verification["verification_status"] == "unverified"
    assert verification["documentation_url"] is None
    assert "not configured" in verification["verification_explanation"]


def test_demand_uses_unique_dated_jobs_and_keeps_undated_out_of_denominator() -> None:
    today = datetime.now(UTC).date().isoformat()
    dated_job = {
        "job_id": "web-1",
        "date_status": "within_window",
        "posting_date": today,
        "location": "Lahore",
        "skills": [
            {"skill_id": "javascript", "requirement_type": "mandatory"},
            {"skill_id": "javascript", "requirement_type": "mandatory"},
        ],
    }
    undated_job = {
        "job_id": "web-2",
        "date_status": "undated",
        "posting_date": None,
        "location": "Karachi",
        "skills": [{"skill_id": "javascript", "requirement_type": "preferred"}],
    }
    alternative_job = {
        "job_id": "web-3",
        "date_status": "within_window",
        "posting_date": today,
        "location": "Islamabad",
        "skills": [{"skill_id": "javascript", "requirement_type": "alternative"}],
    }

    demand = market_dataset._demand_for_track(
        CareerTrack.WEB_DEVELOPMENT,
        [dated_job, undated_job, alternative_job],
        {
            "javascript": {
                "skill_id": "javascript",
                "verification_status": "verified",
            }
        },
    )
    javascript = next(item for item in demand if item["id"] == "javascript")

    assert javascript["mandatory_jobs"] == 1
    assert javascript["preferred_jobs"] == 0
    assert javascript["alternative_jobs"] == 1
    assert javascript["total_jobs"] == 2
    assert javascript["denominator_jobs"] == 2
    assert javascript["demand_percent"] == 100
    assert javascript["jobs_by_city"] == {"Islamabad": 1, "Lahore": 1}


def test_collection_persists_auditable_json_and_csv_exports(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv(
        "MARKET_DATASET_DB_PATH",
        str(tmp_path / "market.sqlite3"),
    )
    monkeypatch.setenv(
        "MARKET_DATASET_EXPORT_DIR",
        str(tmp_path / "exports"),
    )
    now = datetime.now(UTC)
    candidates = {
        CareerTrack.WEB_DEVELOPMENT: [
            market_dataset._job_candidate(
                CareerTrack.WEB_DEVELOPMENT,
                "Mustakbil.com",
                {
                    "title": "Frontend Developer",
                    "company_name": "Example Web",
                    "location": "Lahore, Pakistan",
                    "url": "https://www.mustakbil.com/jobs/job/101",
                    "created_at": now.isoformat(),
                    "description": (
                        "Build a frontend web application and improve its "
                        "user interface. Required Skills: JavaScript and React."
                    ),
                },
                now,
            ),
            market_dataset._job_candidate(
                CareerTrack.WEB_DEVELOPMENT,
                "Mustakbil.com",
                {
                    "title": "Web Developer",
                    "company_name": "Example Remote",
                    "location": "Remote, Pakistan",
                    "url": "https://www.mustakbil.com/jobs/job/102",
                    "description": (
                        "Develop web applications for customers. Qualifications: "
                        "HTML and CSS experience."
                    ),
                },
                now,
            ),
        ],
        CareerTrack.ML_AI_ENGINEERING: [
            market_dataset._job_candidate(
                CareerTrack.ML_AI_ENGINEERING,
                "Bayt via API.SH",
                {
                    "title": "Computer Vision Engineer",
                    "company": "Example Vision",
                    "location": "Islamabad, Pakistan",
                    "url": "https://www.bayt.com/en/pakistan/jobs/cv-103/",
                    "published_at": now.isoformat(),
                    "raw_description": (
                        "Develop and deploy computer vision models. "
                        "Required Qualifications: Python and PyTorch."
                    ),
                },
                now,
            )
        ],
    }

    def collect_track(track, _collected_at):
        return (
            candidates[track],
            [],
            [{"source": track.value, "status": "test collection", "discovered_count": 1}],
        )

    def verify_skill(skill, track):
        return {
            "skill_id": skill["id"],
            "name": skill["name"],
            "career_track": track.value,
            "category": skill["category"],
            "verification_status": "verified",
            "documentation_title": f"{skill['name']} official documentation",
            "documentation_url": "https://docs.example.test/",
            "verification_source_type": "official_documentation",
            "verification_explanation": "Test-only verification fixture.",
            "documentation_sources": [],
            "search_status": "test search",
        }

    monkeypatch.setattr(market_dataset, "_collect_track", collect_track)
    monkeypatch.setattr(market_dataset, "verify_skill", verify_skill)

    snapshot = market_dataset.collect_market_dataset()
    persisted = market_dataset.get_latest_market_dataset()
    roadmap_profile = market_profile_from_dataset(
        snapshot,
        CareerTrack.WEB_DEVELOPMENT,
    )

    assert snapshot["report"]["relevant_unique_jobs_collected"] == 3
    assert snapshot["report"]["jobs_by_track"]["web_development"] == {
        "dated_within_window": 1,
        "undated": 1,
    }
    assert snapshot["report"]["dated_jobs_in_window"] == 2
    assert snapshot["quality_checks"]["passed"] is True
    assert len(snapshot["verified_skill_demand_by_track"]["web_development"]) > 0
    assert persisted is not None
    assert len(persisted["jobs"]) == 3
    assert "raw_description" in persisted["jobs"][0]
    assert roadmap_profile.career_track == CareerTrack.WEB_DEVELOPMENT
    assert {
        skill.skill_id
        for skill in roadmap_profile.skills
    } == {"javascript", "react"}
    assert all(skill.required_mentions == 1 for skill in roadmap_profile.skills)
    assert roadmap_profile.sample_postings[0].required_skills == [
        "JavaScript",
        "React",
    ]

    exports = snapshot["exports"]
    assert all(path for path in exports.values())
    assert (tmp_path / "exports" / "pakistan_market_skills.json").is_file()
    assert (tmp_path / "exports" / "pakistan_market_jobs.csv").is_file()
    assert (tmp_path / "exports" / "pakistan_market_skill_demand.csv").is_file()
    assert (tmp_path / "exports" / "pakistan_market_skill_evidence.csv").is_file()


def test_market_dataset_api_exposes_report_and_export_downloads(
    monkeypatch,
    tmp_path,
) -> None:
    export = tmp_path / "jobs.csv"
    export.write_text("job_id,job_title\n1,Frontend Engineer\n", encoding="utf-8")
    snapshot = {
        "snapshot_id": "snapshot-id",
        "collected_at": "2026-12-22T00:00:00+00:00",
        "report": {"relevant_unique_jobs_collected": 1},
        "exports": {"jobs_csv": str(export)},
        "skills_by_track": {},
    }
    monkeypatch.setattr(agent_api, "collect_market_dataset", lambda _days: snapshot)
    monkeypatch.setattr(agent_api, "get_latest_market_dataset", lambda: snapshot)
    monkeypatch.setattr(agent_api, "cache_market_dataset_profiles", lambda _snapshot: [])
    monkeypatch.setattr(
        agent_api,
        "get_market_dataset_export_path",
        lambda _name: export,
    )
    client = TestClient(app)

    refresh = client.post("/api/agents/market-dataset/refresh?window_days=90")
    latest = client.get("/api/agents/market-dataset/latest")
    download = client.get("/api/agents/market-dataset/export/jobs")

    assert refresh.status_code == 200
    assert refresh.json()["report"]["relevant_unique_jobs_collected"] == 1
    assert latest.status_code == 200
    assert latest.json()["snapshot_id"] == "snapshot-id"
    assert download.status_code == 200
    assert "Frontend Engineer" in download.text


def test_dataset_refresh_updates_the_market_profile_used_by_roadmaps(
    monkeypatch,
) -> None:
    monkeypatch.setattr(market_cache, "_PROFILES", {})
    now = datetime.now(UTC)
    collected_at = now.isoformat()
    job = {
        "job_id": "web-job-1",
        "career_track": CareerTrack.WEB_DEVELOPMENT.value,
        "date_status": "within_window",
        "posting_date": now.date().isoformat(),
        "job_title": "Frontend Engineer",
        "company": "Example",
        "location": "Lahore",
        "source": "Bayt via API.SH",
        "source_url": "https://www.bayt.com/en/pakistan/jobs/frontend-1/",
        "skills": [
            {
                "skill_id": "javascript",
                "skill_name": "JavaScript",
                "requirement_type": "mandatory",
                "evidence": "Strong JavaScript experience is required.",
            },
            {
                "skill_id": "react",
                "skill_name": "React",
                "requirement_type": "mandatory",
                "evidence": "Experience with React is required.",
            },
            {
                "skill_id": "typescript",
                "skill_name": "TypeScript",
                "requirement_type": "alternative",
                "evidence": "TypeScript or JavaScript experience is acceptable.",
            },
        ],
    }
    verification = {
        "verification_status": "unverified",
        "documentation_sources": [],
    }
    snapshot = {
        "snapshot_id": "roadmap-snapshot",
        "collected_at": collected_at,
        "report": {
            "verification_api": "not configured: LANGSEARCH_API_KEY is missing",
            "exclusions_by_reason": {},
            "limitations": [],
        },
        "jobs": [job],
        "skills_by_track": {
            CareerTrack.WEB_DEVELOPMENT.value: [
                {"id": skill_id, "verification": verification}
                for skill_id in ("javascript", "react", "typescript")
            ],
            CareerTrack.ML_AI_ENGINEERING.value: [],
        },
        "exports": {},
    }
    monkeypatch.setattr(agent_api, "collect_market_dataset", lambda _days: snapshot)
    monkeypatch.setattr(agent_api, "get_latest_market_dataset", lambda: snapshot)
    monkeypatch.setattr(
        agent_api,
        "get_market_dataset_export_path",
        lambda _name: None,
    )

    client = TestClient(app)
    refresh = client.post("/api/agents/market-dataset/refresh?window_days=90")
    profile = client.get("/api/agents/market/web_development")

    assert refresh.status_code == 200
    assert profile.status_code == 200
    assert profile.json()["snapshot_id"] == "roadmap-snapshot"
    assert {
        skill["skill_id"]
        for skill in profile.json()["skills"]
    } == {"javascript", "react", "typescript"}
    typescript = next(
        skill
        for skill in profile.json()["skills"]
        if skill["skill_id"] == "typescript"
    )
    assert typescript["required_mentions"] == 0
    assert typescript["alternative_mentions"] == 1
    assert profile.json()["sample_postings"][0]["alternative_skills"] == [
        "TypeScript",
    ]

