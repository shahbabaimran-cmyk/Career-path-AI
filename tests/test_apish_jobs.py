import json
from urllib.parse import parse_qs, urlparse

from app.agent_schemas import CareerTrack
from services.market import apish_jobs


def test_missing_apish_key_does_not_make_a_request(monkeypatch) -> None:
    monkeypatch.delenv("APISH_KEY", raising=False)

    def unexpected_request(*_args, **_kwargs):
        raise AssertionError("API.SH should not be called without a key")

    monkeypatch.setattr(apish_jobs, "urlopen", unexpected_request)

    records, status = apish_jobs.search_pakistan_job_results(
        CareerTrack.WEB_DEVELOPMENT
    )

    assert records == []
    assert "APISH_KEY is missing" in status


def test_bayt_search_and_details_use_api_sh_and_keep_source_text(monkeypatch) -> None:
    requested = []
    responses = [
        {
            "jobs": [
                {
                    "title": "Frontend Developer",
                    "url": "https://www.bayt.com/en/pakistan/jobs/frontend-123/",
                    "company": "Example Software",
                    "locations": ["Lahore", "Pakistan"],
                    "summary": "Build a React web application.",
                    "posted_at": "2026-06-01T10:00:00Z",
                    "tags": ["React"],
                }
            ],
            "credits_used": 1,
        },
        {
            "title": "Frontend Developer",
            "company": "Example Software",
            "locations": ["Lahore, Pakistan"],
            "date_posted": "2026-06-01T10:00:00Z",
            "description_html": (
                "<p>Requirements: JavaScript, React, and REST APIs.</p>"
            ),
            "skills": ["React", "JavaScript"],
            "expired": False,
            "credits_used": 1,
        },
    ]

    class FakeResponse:
        status = 200

        def __init__(self, value):
            self.body = json.dumps(value).encode()

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def read(self, _limit):
            return self.body

    def fake_urlopen(request, timeout):
        requested.append((request, timeout))
        return FakeResponse(responses.pop(0))

    monkeypatch.setenv("APISH_KEY", "test-api-key")
    monkeypatch.setattr(apish_jobs, "urlopen", fake_urlopen)

    records, status = apish_jobs.search_pakistan_job_results(
        CareerTrack.WEB_DEVELOPMENT
    )

    search_request, detail_request = (item[0] for item in requested)
    search_query = parse_qs(urlparse(search_request.full_url).query)
    detail_query = parse_qs(urlparse(detail_request.full_url).query)
    assert len(requested) == 2
    assert all(timeout == 20 for _, timeout in requested)
    assert search_request.get_header("X-api-key") == "test-api-key"
    assert detail_request.get_header("X-api-key") == "test-api-key"
    assert "test-api-key" not in search_request.full_url
    assert search_query["q"] == ["web developer"]
    assert search_query["country"] == ["pakistan"]
    assert search_query["posted_within"] == ["30d"]
    assert detail_query["url"] == [
        "https://www.bayt.com/en/pakistan/jobs/frontend-123/"
    ]
    assert records[0]["detailed"] is True
    assert records[0]["location"] == "Lahore, Pakistan"
    assert "Requirements: JavaScript, React, and REST APIs." in records[0]["text"]
    assert "Skills: React, JavaScript" in records[0]["text"]
    assert records[0]["raw_description"] == (
        "Requirements: JavaScript, React, and REST APIs."
    )
    assert "2 credits used" in status


def test_apish_http_errors_are_reported_without_fallback_success(monkeypatch) -> None:
    class FakeResponse:
        status = 503

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def read(self, _limit):
            return b'{"success": false}'

    monkeypatch.setenv("APISH_KEY", "test-api-key")
    monkeypatch.setattr(apish_jobs, "urlopen", lambda *_args, **_kwargs: FakeResponse())

    records, status = apish_jobs.search_pakistan_job_results(
        CareerTrack.ML_AI_ENGINEERING
    )

    assert records == []
    assert "search failed: HTTP 503" in status
