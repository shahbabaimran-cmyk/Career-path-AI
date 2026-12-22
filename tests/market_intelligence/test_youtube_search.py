from testing_mcp import (
    build_search_arguments,
    deduplicate_video_records,
    extract_video_records,
    has_empty_search_results,
    metadata_fields,
    normalize_video_record,
    parse_response,
    video_record_checks,
)


def test_builds_keyword_query_and_caps_optional_result_count() -> None:
    descriptor = {
        "input_schema": {
            "type": "object",
            "properties": {
                "search_query": {"type": "string"},
                "maxResults": {"type": "integer", "minimum": 1, "maximum": 20},
            },
            "required": ["search_query"],
        }
    }

    assert build_search_arguments(descriptor, "machine learning") == {
        "search_query": "machine learning",
        "maxResults": 5,
    }


def test_sets_a_required_result_limit_only_when_schema_identifies_it() -> None:
    descriptor = {
        "input_schema": {
            "properties": {
                "query": {"type": "string"},
                "num_results": {"type": "integer", "minimum": 1, "maximum": 4},
            },
            "required": ["query", "num_results"],
        }
    }

    assert build_search_arguments(descriptor, "roadmap", result_limit=5) == {
        "query": "roadmap",
        "num_results": 4,
    }


def test_required_unknown_search_arguments_prevent_automatic_call() -> None:
    descriptor = {
        "input_schema": {
            "properties": {
                "query": {"type": "string"},
                "region": {"type": "string"},
            },
            "required": ["query", "region"],
        }
    }

    assert build_search_arguments(descriptor, "machine learning") is None


def test_parses_video_records_and_checks_metadata_shape() -> None:
    response = parse_response(
        '{"videos":[{"videoId":"abcdefghijk","title":"A video",'
        '"url":"https://www.youtube.com/watch?v=abcdefghijk",'
        '"channel":{"name":"Example channel"},"publishedTime":"today"}]}'
    )
    records = extract_video_records(response)

    assert len(records) == 1
    assert {"videoId", "title", "url", "channel", "name", "publishedTime"} <= set(
        metadata_fields(records)
    )
    assert video_record_checks(records[0]) == {
        "video_id": "abcdefghijk",
        "video_id_format_valid": True,
        "returned_url": "https://www.youtube.com/watch?v=abcdefghijk",
        "returned_url_is_youtube": True,
    }


def test_handles_empty_and_unexpected_search_responses() -> None:
    assert parse_response("[]") == []
    assert extract_video_records([]) == []
    assert has_empty_search_results({"videos": []})
    assert not has_empty_search_results({"channels": []})
    assert parse_response("upstream returned an unstructured message") == (
        "upstream returned an unstructured message"
    )


def test_normalizes_only_returned_metadata_and_uses_null_for_missing_fields() -> None:
    record = normalize_video_record(
        {
            "videoId": "abcdefghijk",
            "title": {"runs": [{"text": "AI roadmap"}]},
            "channel": {"name": "Example"},
            "duration": "12:34",
            "viewCount": 1234,
            "publishedTimeText": "2 weeks ago",
        },
        "AI roadmap query",
        "2026-12-06T00:00:00+00:00",
    )

    assert record["video_id"] == "abcdefghijk"
    assert record["title"] == "AI roadmap"
    assert record["channel"] == "Example"
    assert record["url"] is None
    assert record["published_at"] == "2 weeks ago"
    assert record["description"] is None
    assert record["duration"] == "12:34"
    assert record["view_count"] == 1234


def test_does_not_mistake_thumbnail_image_links_for_video_urls() -> None:
    record = normalize_video_record(
        {
            "videoId": "abcdefghijk",
            "title": "AI roadmap",
            "thumbnails": [{"url": "https://yt3.ggpht.com/channel-image"}],
        },
        "AI roadmap query",
        "collected",
    )

    assert record["url"] is None


def test_accepts_a_returned_youtube_video_url() -> None:
    record = normalize_video_record(
        {
            "videoId": "abcdefghijk",
            "title": "AI roadmap",
            "url": "https://www.youtube.com/watch?v=abcdefghijk",
        },
        "AI roadmap query",
        "collected",
    )

    assert record["url"] == "https://www.youtube.com/watch?v=abcdefghijk"


def test_deduplicates_by_video_id_and_keeps_all_discovery_queries() -> None:
    first = normalize_video_record(
        {"videoId": "abcdefghijk", "title": "AI roadmap"},
        "query one",
        "collected",
    )
    second = normalize_video_record(
        {"videoId": "abcdefghijk", "title": "AI roadmap", "description": "Details"},
        "query two",
        "collected",
    )

    unique, duplicate_count = deduplicate_video_records([first, second])

    assert duplicate_count == 1
    assert len(unique) == 1
    assert unique[0]["search_queries"] == ["query one", "query two"]
    assert unique[0]["description"] == "Details"
