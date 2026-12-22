from testing_mcp import (
    capability_statuses,
    describe_tools,
    find_search_tools,
    find_search_tools_from_descriptors,
)


class FakeInputSchema:
    @staticmethod
    def model_json_schema() -> dict:
        return {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        }


class FakeTool:
    name = "youtube_video_search"
    description = "Search YouTube videos by keyword."

    @staticmethod
    def get_input_schema() -> FakeInputSchema:
        return FakeInputSchema()


def test_describes_discovered_tool_and_recognizes_query_schema() -> None:
    tools = [FakeTool()]
    descriptors = describe_tools(tools)

    assert descriptors[0]["name"] == "youtube_video_search"
    assert descriptors[0]["input_schema"]["required"] == ["query"]
    assert len(find_search_tools(tools, descriptors)) == 1


def test_absent_tools_are_not_tested_until_a_catalog_is_available() -> None:
    statuses = capability_statuses([])

    assert set(statuses.values()) == {"NOT TESTED"}


def test_capabilities_not_exposed_in_discovered_catalog_are_unsupported() -> None:
    statuses = capability_statuses(describe_tools([FakeTool()]))

    assert statuses["YouTube video search"] == "PASS"
    assert statuses["Keyword video search"] == "PASS"
    assert statuses["Video details"] == "NOT SUPPORTED"
    assert statuses["Channel information"] == "NOT SUPPORTED"
    assert statuses["Captions or transcripts"] == "NOT SUPPORTED"


def test_search_tool_with_unrecognized_query_schema_is_not_mislabeled_unsupported() -> None:
    descriptor = {
        "name": "youtube_video_search",
        "description": "Search YouTube videos.",
        "input_schema": {"properties": {"searchText": {"type": "string"}}},
    }

    statuses = capability_statuses([descriptor])

    assert statuses["YouTube video search"] == "PASS"
    assert statuses["Keyword video search"] == "NOT TESTED"


def test_finds_generic_search_by_its_exposed_endpoint_and_query_schema() -> None:
    descriptor = {
        "name": "Search",
        "description": "Search",
        "input_schema": {
            "type": "object",
            "properties": {
                "_endpoint": {"default": "/search/", "hidden": True},
                "q": {"type": "string", "description": "Search query"},
            },
        },
    }

    assert find_search_tools_from_descriptors([descriptor]) == [descriptor]
    assert capability_statuses([descriptor])["Keyword video search"] == "PASS"
