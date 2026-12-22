import json
from urllib.parse import parse_qs, urlparse

from services.market import pakistan_jobs, web_search, youtube
from app.agent_schemas import CareerTrack


def test_listing_parser_keeps_job_links_and_ignores_view_links() -> None:
    parser = pakistan_jobs._ListingParser()
    parser.feed(
        '<a href="/jobs/job/123" title="Junior Web Developer">Open</a>'
        '<a href="/jobs/job/123">View job</a>'
        '<a href="/jobs/job/456">Senior AI Engineer</a>'
    )

    assert parser.jobs == [
        {
            "url": "https://www.mustakbil.com/jobs/job/123",
            "title": "Junior Web Developer",
        },
        {
            "url": "https://www.mustakbil.com/jobs/job/456",
            "title": "Senior AI Engineer",
        },
    ]


def test_detail_parser_extracts_job_content_and_stops_before_recommendations() -> None:
    parser = pakistan_jobs._DetailParser()
    parser.feed(
        "<main><h1>Junior Web Developer</h1>"
        '<a href="/companies/company/10">Example Software</a>'
        "<p>Posted on 2 Jan 2026 in Lahore, Pakistan.</p>"
        "<h2>Requirements</h2><p>JavaScript and React experience required.</p>"
        "<h2>More roles like this</h2><p>Irrelevant recommendation text.</p>"
        "</main>"
    )

    text = " ".join(parser.text_parts)
    assert parser.title.strip() == "Junior Web Developer"
    assert parser.company_links == ["Example Software"]
    assert "JavaScript and React" in text
    assert "Irrelevant recommendation text" not in text


def test_job_scraper_returns_track_filtered_pakistan_listings(monkeypatch) -> None:
    listing_html = (
        '<a href="/jobs/job/101" title="Junior Web Developer">Open</a>'
        '<a href="/jobs/job/202" title="AI Engineer">Open</a>'
    )
    details = {
        "https://www.mustakbil.com/jobs/job/101": (
            "<main><h1>Junior Web Developer</h1>"
            '<a href="/companies/company/10">Example Web</a>'
            "<p>Posted on 2 Jan 2026. Lahore, Pakistan.</p>"
            "<h2>Requirements</h2><p>JavaScript and React are required.</p></main>"
        ),
        "https://www.mustakbil.com/jobs/job/202": (
            "<main><h1>AI Engineer</h1>"
            '<a href="/companies/company/20">Example AI</a>'
            "<p>Posted on 3 Jan 2026. Islamabad, Pakistan.</p>"
            "<h2>Requirements</h2><p>Python and machine learning required.</p></main>"
        ),
    }
    requested_urls: list[str] = []

    def fake_fetch(url: str) -> str:
        requested_urls.append(url)
        return details.get(url, listing_html)

    monkeypatch.setattr(pakistan_jobs, "_fetch_html", fake_fetch)

    web_jobs, web_duplicates = pakistan_jobs.scrape_pakistan_jobs("web_development")
    ml_jobs, ml_duplicates = pakistan_jobs.scrape_pakistan_jobs("ml_ai_engineering")

    assert web_duplicates == ml_duplicates == 0
    assert [job["title"] for job in web_jobs] == ["Junior Web Developer"]
    assert [job["title"] for job in ml_jobs] == ["AI Engineer"]
    assert web_jobs[0]["location"] == "Lahore, Pakistan"
    assert ml_jobs[0]["company_name"] == "Example AI"
    assert (
        "https://www.mustakbil.com/jobs/pakistan/online/computer-software"
        in requested_urls
    )


def test_optional_rapidapi_adapters_report_unconfigured_credentials(monkeypatch) -> None:
    monkeypatch.delenv("RAPIDAPI_API_KEY", raising=False)
    monkeypatch.delenv("RAPIDAPI_SEARCH_HOST", raising=False)
    monkeypatch.delenv("RAPIDAPI_SEARCH_ENDPOINT", raising=False)

    urls, search_status = web_search.search_pakistan_job_urls(
        CareerTrack.WEB_DEVELOPMENT
    )
    videos, youtube_status = youtube.search_latest_videos(
        CareerTrack.WEB_DEVELOPMENT
    )

    assert urls == []
    assert "not configured" in search_status
    assert videos == []
    assert "missing" in youtube_status


def test_youtube_parser_normalizes_and_deduplicates_results() -> None:
    records = youtube._video_records(
        {
            "videos": [
                {
                    "videoId": "abcdefghijk",
                    "title": {"runs": [{"text": "Latest Python lesson"}]},
                    "author": {"name": "Learning Channel"},
                },
                {
                    "videoId": "abcdefghijk",
                    "title": "Duplicate result",
                },
                {
                    "videoId": "invalid",
                    "title": "Invalid video id",
                },
            ]
        }
    )

    assert len(records) == 1
    assert records[0].title == "Latest Python lesson"
    assert records[0].channel == "Learning Channel"
    assert records[0].url == "https://www.youtube.com/watch?v=abcdefghijk"
    assert youtube._age_in_days("3 years ago") > 365


def test_youtube_search_requests_and_keeps_only_recent_uploads(monkeypatch) -> None:
    captured_urls = []
    payload = json.dumps(
        {
            "videos": [
                {
                    "videoId": "abcdefghijk",
                    "title": "Recent upload",
                    "publishedTimeText": "2 weeks ago",
                },
                {
                    "videoId": "lmnopqrstuv",
                    "title": "Old upload",
                    "publishedTimeText": "2 years ago",
                },
            ]
        }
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
        assert timeout == 10
        captured_urls.append(request.full_url)
        return FakeResponse()

    monkeypatch.setenv("RAPIDAPI_API_KEY", "test-key")
    monkeypatch.setenv("RAPIDAPI_YOUTUBE_HOST", "youtube138.p.rapidapi.com")
    monkeypatch.setattr(youtube, "urlopen", fake_urlopen)

    videos, status = youtube.search_latest_videos(CareerTrack.WEB_DEVELOPMENT)

    assert len(captured_urls) == 1
    query = parse_qs(urlparse(captured_urls[0]).query)["q"][0]
    assert "after:" in query
    assert [video.title for video in videos] == ["Recent upload"]
    assert "past year" in status
