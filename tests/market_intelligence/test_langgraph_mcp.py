import asyncio
import json

import pytest

from testing_mcp import (
    MCPToolCallError,
    SEARCH_QUERIES,
    build_roadmap_search_graph,
)


class FakeSearchTool:
    def __init__(self) -> None:
        self.calls = []

    async def ainvoke(self, arguments: dict) -> dict:
        self.calls.append(arguments)
        if arguments["query"] == SEARCH_QUERIES[0]:
            return {
                "videos": [
                    {"videoId": "abcdefghijk", "title": "First result"}
                ]
            }
        if arguments["query"] == SEARCH_QUERIES[1]:
            return {
                "videos": [
                    {
                        "videoId": "abcdefghijk",
                        "title": "First result",
                        "description": "Returned by the second search too.",
                    }
                ]
            }
        if arguments["query"] == SEARCH_QUERIES[2]:
            return {
                "videos": [
                    {"videoId": "lmnopqrstuv", "title": "Second result"}
                ]
            }
        return {"videos": []}


def search_descriptor() -> dict:
    return {
        "name": "youtube_video_search",
        "description": "Search YouTube videos by keyword.",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 10},
            },
            "required": ["query"],
        },
    }


def test_langgraph_search_normalizes_deduplicates_and_saves(tmp_path) -> None:
    tool = FakeSearchTool()
    output_path = tmp_path / "market_intelligence" / "youtube_ai_roadmaps.json"
    graph = build_roadmap_search_graph(
        tool,
        search_descriptor(),
        output_path=output_path,
    )

    result = asyncio.run(graph.ainvoke({}))
    saved_records = json.loads(output_path.read_text(encoding="utf-8"))

    assert [call["query"] for call in tool.calls] == list(SEARCH_QUERIES)
    assert all(call["limit"] == 5 for call in tool.calls)
    assert result["summary"]["queries_executed"] == 5
    assert result["summary"]["videos_retrieved"] == 3
    assert result["summary"]["unique_videos"] == 2
    assert result["summary"]["duplicate_count"] == 1
    assert result["records"][0]["search_queries"] == list(SEARCH_QUERIES[:2])
    assert result["records"][0]["description"] == "Returned by the second search too."
    assert result["records"][0]["url"] is None
    assert len(saved_records) == 2
    assert set(saved_records[0]) == {
        "video_id",
        "title",
        "channel",
        "url",
        "published_at",
        "description",
        "duration",
        "view_count",
        "search_queries",
        "collected_at",
    }


def test_langgraph_surfaces_connection_and_tool_errors(tmp_path) -> None:
    class FailedTool:
        async def ainvoke(self, arguments: dict) -> object:
            assert arguments["query"] == SEARCH_QUERIES[0]
            raise ConnectionError("MCP transport unavailable")

    graph = build_roadmap_search_graph(
        FailedTool(),
        search_descriptor(),
        output_path=tmp_path / "not-written.json",
    )

    with pytest.raises(ConnectionError, match="MCP transport unavailable"):
        asyncio.run(graph.ainvoke({}))


def test_langgraph_surfaces_server_reported_tool_errors(tmp_path) -> None:
    class FailedTool:
        async def ainvoke(self, arguments: dict) -> object:
            assert arguments["query"] == SEARCH_QUERIES[0]
            return type(
                "FailedToolMessage",
                (),
                {"status": "error", "content": "API rejected the request"},
            )()

    graph = build_roadmap_search_graph(
        FailedTool(),
        search_descriptor(),
        output_path=tmp_path / "not-written.json",
    )

    with pytest.raises(MCPToolCallError, match="API rejected the request"):
        asyncio.run(graph.ainvoke({}))
