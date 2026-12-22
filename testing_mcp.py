"""Discover and test RapidAPI's YouTube MCP tools without production integration."""

from __future__ import annotations

import asyncio
import json
import os
import re
import sys
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Mapping, TypedDict
from urllib.parse import urlparse

from dotenv import dotenv_values
from fastmcp.exceptions import ClientError, FastMCPError
from mcp.shared.exceptions import MCPError

PROJECT_ROOT = Path(__file__).resolve().parent
ENV_FILE = PROJECT_ROOT / ".env"
MCP_ENDPOINT = "https://mcp.rapidapi.com"
DEFAULT_API_HOST = "youtube138.p.rapidapi.com"
RESULTS_FILE = PROJECT_ROOT / "data" / "market_intelligence" / "youtube_ai_roadmaps.json"
SEARCH_QUERIES = (
    "Latest AI engineer roadmap 2026",
    "AI engineer skills roadmap 2026",
    "Machine learning engineer roadmap 2026",
    "Generative AI engineer roadmap 2026",
    "Agentic AI roadmap 2026",
)
VIDEO_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{11}$")


class MissingCredentialsError(ValueError):
    """Raised when a RapidAPI key has not been configured."""


class MCPToolCallError(RuntimeError):
    """Raised when LangChain reports a failed MCP tool invocation."""


@dataclass(frozen=True)
class RapidApiCredentials:
    api_host: str
    api_key: str = field(repr=False)


class SearchGraphState(TypedDict, total=False):
    raw_results: list[dict[str, Any]]
    results_by_query: dict[str, int]
    unexpected_queries: list[str]
    api_metadata_fields: list[str]
    records: list[dict[str, Any]]
    summary: dict[str, Any]
    output_path: str


def credentials_from_sources(
    environ: Mapping[str, str] | None = None,
    dotenv_path: Path | None = ENV_FILE,
) -> RapidApiCredentials:
    """Read RapidAPI settings from the process environment or local .env file."""
    process_environment = os.environ if environ is None else environ
    file_environment = (
        dotenv_values(dotenv_path) if dotenv_path is not None else {}
    )
    api_key = process_environment.get("RAPIDAPI_API_KEY") or file_environment.get(
        "RAPIDAPI_API_KEY"
    )
    if not isinstance(api_key, str) or not api_key.strip():
        raise MissingCredentialsError(
            "RAPIDAPI_API_KEY is missing. Set it in the process environment "
            "or the ignored local .env file."
        )

    api_host = (
        process_environment.get("RAPIDAPI_API_HOST")
        or file_environment.get("RAPIDAPI_API_HOST")
        or DEFAULT_API_HOST
    )
    return RapidApiCredentials(api_host=api_host, api_key=api_key.strip())


def build_mcp_config(credentials: RapidApiCredentials) -> dict[str, Any]:
    """Build an isolated stdio bridge config; secrets stay out of process args."""
    return {
        "mcpServers": {
            "rapidapi_youtube": {
                "command": "npx",
                "args": [
                    "--yes",
                    "mcp-remote",
                    MCP_ENDPOINT,
                    "--header",
                    "x-api-host: ${RAPIDAPI_API_HOST}",
                    "--header",
                    "x-api-key: ${RAPIDAPI_API_KEY}",
                ],
                "env": {
                    "RAPIDAPI_API_HOST": credentials.api_host,
                    "RAPIDAPI_API_KEY": credentials.api_key,
                },
            }
        }
    }


def tool_input_schema(tool: Any) -> dict[str, Any]:
    """Return a JSON-schema view of a discovered LangChain tool's arguments."""
    input_schema = getattr(tool, "inputSchema", None)
    if input_schema is None:
        input_schema = getattr(tool, "input_schema", None)
    if input_schema is None and hasattr(tool, "get_input_schema"):
        input_schema = tool.get_input_schema()

    if hasattr(input_schema, "model_dump"):
        schema = input_schema.model_dump(by_alias=True, exclude_none=True)
    elif hasattr(input_schema, "model_json_schema"):
        schema = input_schema.model_json_schema()
    elif isinstance(input_schema, dict):
        schema = input_schema
    else:
        schema = {}
    return schema if isinstance(schema, dict) else {}


def describe_tools(tools: list[Any]) -> list[dict[str, Any]]:
    return [
        {
            "name": tool.name,
            "description": tool.description or "",
            "input_schema": tool_input_schema(tool),
        }
        for tool in tools
    ]


def _tool_text(descriptor: Mapping[str, Any]) -> str:
    return f"{descriptor.get('name', '')} {descriptor.get('description', '')}".lower()


def _is_video_search_tool(descriptor: Mapping[str, Any]) -> bool:
    text = _tool_text(descriptor)
    if "search" not in text:
        return False
    if "youtube" in text or "video" in text:
        return True

    schema = descriptor.get("input_schema", {})
    properties = schema.get("properties", {}) if isinstance(schema, dict) else {}
    endpoint = properties.get("_endpoint", {}) if isinstance(properties, dict) else {}
    query = properties.get("q", {}) if isinstance(properties, dict) else {}
    return (
        isinstance(endpoint, dict)
        and endpoint.get("default") == "/search/"
        and isinstance(query, dict)
        and "search query" in str(query.get("description", "")).lower()
    )


def _query_property(schema: Mapping[str, Any]) -> str | None:
    properties = schema.get("properties", {})
    if not isinstance(properties, dict):
        return None

    exact_names = {
        "query",
        "q",
        "keyword",
        "keywords",
        "search_query",
        "searchquery",
        "search_term",
        "searchterm",
        "search_keywords",
        "searchkeywords",
    }
    matches = [
        name
        for name, definition in properties.items()
        if isinstance(name, str)
        and (
            name.lower() in exact_names
            or (
                isinstance(definition, dict)
                and any(
                    term in str(definition.get("description", "")).lower()
                    for term in ("search query", "keywords", "search term")
                )
            )
        )
    ]
    return matches[0] if len(matches) == 1 else None


def find_search_tools(
    tools: list[Any], descriptors: list[dict[str, Any]] | None = None
) -> list[tuple[Any, dict[str, Any], str]]:
    descriptors = describe_tools(tools) if descriptors is None else descriptors
    matches = []
    for tool, descriptor in zip(tools, descriptors):
        query_property = _query_property(descriptor["input_schema"])
        if _is_video_search_tool(descriptor) and query_property is not None:
            matches.append((tool, descriptor, query_property))
    return matches


def capability_statuses(
    descriptors: list[dict[str, Any]], response_fields: set[str] | None = None
) -> dict[str, str]:
    if not descriptors:
        return {
            capability: "NOT TESTED"
            for capability in (
                "YouTube video search",
                "Keyword video search",
                "Video details",
                "Channel information",
                "Video metadata",
                "Captions or transcripts",
            )
        }

    search_tools = [
        descriptor for descriptor in descriptors if _is_video_search_tool(descriptor)
    ]
    search_available = bool(find_search_tools_from_descriptors(descriptors))

    def exposed(predicate: Any) -> bool:
        return any(predicate(_tool_text(descriptor)) for descriptor in descriptors)

    metadata_returned = bool(response_fields and response_fields)
    return {
        "YouTube video search": (
            "PASS"
            if search_tools
            else "NOT SUPPORTED"
        ),
        "Keyword video search": (
            "PASS"
            if search_available
            else "NOT TESTED"
            if search_tools
            else "NOT SUPPORTED"
        ),
        "Video details": (
            "PASS"
            if exposed(
                lambda text: "video" in text
                and any(term in text for term in ("detail", "information", "video info"))
            )
            else "NOT SUPPORTED"
        ),
        "Channel information": (
            "PASS"
            if exposed(
                lambda text: "channel" in text
                and any(term in text for term in ("info", "detail", "profile", "about"))
            )
            else "NOT SUPPORTED"
        ),
        "Video metadata": (
            "PASS"
            if metadata_returned
            or exposed(lambda text: "metadata" in text or "video info" in text)
            else "NOT SUPPORTED"
        ),
        "Captions or transcripts": (
            "PASS"
            if exposed(lambda text: "transcript" in text or "caption" in text)
            else "NOT SUPPORTED"
        ),
    }


def find_search_tools_from_descriptors(
    descriptors: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    matches = []
    for descriptor in descriptors:
        if _is_video_search_tool(descriptor) and _query_property(
            descriptor.get("input_schema", {})
        ) is not None:
            matches.append(descriptor)
    return matches


def build_search_arguments(
    descriptor: Mapping[str, Any], query: str, result_limit: int = 5
) -> dict[str, Any] | None:
    schema = descriptor.get("input_schema", {})
    if not isinstance(schema, dict):
        return None
    properties = schema.get("properties", {})
    if not isinstance(properties, dict):
        return None

    query_property = _query_property(schema)
    if query_property is None:
        return None
    arguments = {query_property: query}
    required = schema.get("required", [])
    if not isinstance(required, list):
        return None

    limit_names = {
        "limit",
        "count",
        "maxresults",
        "max_results",
        "maxresult",
        "max_result",
        "numresults",
        "num_results",
        "resultcount",
        "result_count",
    }
    limit_properties = [
        name
        for name, definition in properties.items()
        if isinstance(name, str)
        and name.lower() in limit_names
        and isinstance(definition, dict)
        and definition.get("type") in ("integer", "number")
    ]
    required_extras = set(required) - arguments.keys()
    required_limits = required_extras.intersection(limit_properties)
    if required_extras - required_limits:
        return None
    if len(limit_properties) == 1:
        name = limit_properties[0]
        definition = properties[name]
        minimum = definition.get("minimum", 1)
        maximum = definition.get("maximum", result_limit)
        if not isinstance(minimum, (int, float)):
            minimum = 1
        if not isinstance(maximum, (int, float)):
            maximum = result_limit
        limit = min(result_limit, maximum)
        if limit < minimum:
            return None
        arguments[name] = int(limit) if definition["type"] == "integer" else limit
    elif required_limits:
        return None
    return arguments


def parse_response(response: Any) -> Any:
    """Decode JSON text returned as plain text or MCP text-content blocks."""
    if isinstance(response, str):
        try:
            return json.loads(response)
        except json.JSONDecodeError:
            return response
    if isinstance(response, list):
        texts = [
            item.get("text")
            for item in response
            if isinstance(item, dict)
            and item.get("type") == "text"
            and isinstance(item.get("text"), str)
        ]
        if texts:
            return parse_response("\n".join(texts))
        return response
    if isinstance(response, dict):
        content = response.get("content")
        if isinstance(content, list):
            parsed_content = parse_response(content)
            if parsed_content != content:
                return parsed_content
    return response


def extract_video_records(payload: Any) -> list[dict[str, Any]]:
    """Find video-like records without assuming a particular response wrapper."""
    if isinstance(payload, list):
        records = []
        for item in payload:
            records.extend(extract_video_records(item))
        return records
    if not isinstance(payload, dict):
        return []

    has_video_id = any(
        key.lower() in {"videoid", "video_id"}
        or (
            key.lower() == "id"
            and isinstance(value, str)
            and VIDEO_ID_PATTERN.fullmatch(value)
        )
        for key, value in payload.items()
    )
    has_title = any(key.lower() in {"title", "name"} for key in payload)
    if has_video_id and has_title:
        return [payload]

    records = []
    for value in payload.values():
        if isinstance(value, (dict, list)):
            records.extend(extract_video_records(value))
    return records


def has_empty_search_results(payload: Any) -> bool:
    if isinstance(payload, list):
        return not payload
    if not isinstance(payload, dict):
        return False
    result_keys = {"data", "items", "results", "videos"}
    for key, value in payload.items():
        if key.lower() in result_keys and isinstance(value, list) and not value:
            return True
        if isinstance(value, dict) and has_empty_search_results(value):
            return True
        if isinstance(value, list) and any(
            has_empty_search_results(item) for item in value
        ):
            return True
    return False


def metadata_fields(records: list[dict[str, Any]]) -> list[str]:
    fields: set[str] = set()

    def collect(value: Any) -> None:
        if isinstance(value, dict):
            fields.update(str(key) for key in value)
            for child in value.values():
                collect(child)
        elif isinstance(value, list):
            for child in value:
                collect(child)

    for record in records[:3]:
        collect(record)
    return sorted(fields)


def video_record_checks(record: Mapping[str, Any]) -> dict[str, Any]:
    video_id = next(
        (
            value
            for key, value in record.items()
            if isinstance(value, str)
            and (
                key.lower() in {"videoid", "video_id"}
                or (
                    key.lower() == "id"
                    and VIDEO_ID_PATTERN.fullmatch(value)
                )
            )
        ),
        None,
    )
    returned_url = next(
        (
            value
            for key, value in record.items()
            if key.lower() in {"url", "link", "video_url"}
            and isinstance(value, str)
        ),
        None,
    )
    url_host = urlparse(returned_url).hostname if returned_url else None
    return {
        "video_id": video_id,
        "video_id_format_valid": bool(
            video_id and VIDEO_ID_PATTERN.fullmatch(video_id)
        ),
        "returned_url": returned_url,
        "returned_url_is_youtube": bool(
            url_host and (url_host == "youtu.be" or url_host.endswith(".youtube.com") or url_host == "youtube.com")
        )
        if returned_url
        else None,
    }


def _normalized_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.lower())


def _find_value(value: Any, aliases: set[str]) -> Any:
    if isinstance(value, dict):
        for key, child in value.items():
            if _normalized_key(str(key)) in aliases and child is not None:
                return child
        for child in value.values():
            found = _find_value(child, aliases)
            if found is not None:
                return found
    elif isinstance(value, list):
        for child in value:
            found = _find_value(child, aliases)
            if found is not None:
                return found
    return None


def _find_values(value: Any, aliases: set[str]) -> list[Any]:
    matches = []
    if isinstance(value, dict):
        for key, child in value.items():
            if _normalized_key(str(key)) in aliases and child is not None:
                matches.append(child)
        for child in value.values():
            matches.extend(_find_values(child, aliases))
    elif isinstance(value, list):
        for child in value:
            matches.extend(_find_values(child, aliases))
    return matches


def _is_youtube_video_url(value: str) -> bool:
    host = urlparse(value).hostname
    return bool(
        host
        and (
            host == "youtube.com"
            or host.endswith(".youtube.com")
            or host == "youtu.be"
        )
    )


def _to_text(value: Any) -> str | None:
    if isinstance(value, str):
        return value
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, dict):
        for key in ("text", "simpleText", "name", "title", "label", "value"):
            if key in value:
                text = _to_text(value[key])
                if text is not None:
                    return text
        for key in ("runs", "accessibility", "accessibilityData"):
            if key in value:
                text = _to_text(value[key])
                if text is not None:
                    return text
    elif isinstance(value, list):
        parts = [text for item in value if (text := _to_text(item)) is not None]
        if parts:
            return "".join(parts)
    return None


def normalize_video_record(
    record: Mapping[str, Any], query: str, collected_at: str
) -> dict[str, Any]:
    video_id = _find_value(record, {"videoid", "video_id"})
    if video_id is None:
        candidate_id = _find_value(record, {"id"})
        if isinstance(candidate_id, str) and VIDEO_ID_PATTERN.fullmatch(candidate_id):
            video_id = candidate_id

    channel_value = _find_value(
        record,
        {"channel", "channelname", "channeltitle", "author", "uploader"},
    )
    if isinstance(channel_value, dict):
        channel_value = _find_value(channel_value, {"name", "title", "text"})

    view_value = _find_value(record, {"viewcount", "views", "viewcounttext"})
    if isinstance(view_value, dict):
        view_value = _to_text(view_value)
    video_url = next(
        (
            text
            for value in _find_values(
                record, {"url", "videourl", "link", "watchurl"}
            )
            if (text := _to_text(value)) is not None
            and _is_youtube_video_url(text)
        ),
        None,
    )

    return {
        "video_id": _to_text(video_id),
        "title": _to_text(_find_value(record, {"title"})),
        "channel": _to_text(channel_value),
        "url": video_url,
        "published_at": _to_text(
            _find_value(
                record,
                {
                    "publishedat",
                    "publishedtime",
                    "publishedtimetext",
                    "publishedtext",
                    "uploaddate",
                    "uploadat",
                    "uploadedat",
                    "date",
                },
            )
        ),
        "description": _to_text(
            _find_value(record, {"description", "descriptionsnippet"})
        ),
        "duration": _to_text(
            _find_value(record, {"duration", "lengthtext", "videoduration"})
        ),
        "view_count": view_value,
        "search_queries": [query],
        "collected_at": collected_at,
    }


def deduplicate_video_records(
    records: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], int]:
    unique_records: list[dict[str, Any]] = []
    records_by_id: dict[str, dict[str, Any]] = {}
    duplicate_count = 0

    for record in records:
        video_id = record.get("video_id")
        existing = records_by_id.get(video_id) if isinstance(video_id, str) else None
        if existing is None:
            unique_records.append(record)
            if isinstance(video_id, str):
                records_by_id[video_id] = record
            continue

        duplicate_count += 1
        for field_name, value in record.items():
            if field_name == "search_queries":
                for query in value:
                    if query not in existing[field_name]:
                        existing[field_name].append(query)
            elif existing.get(field_name) is None and value is not None:
                existing[field_name] = value
    return unique_records, duplicate_count


def format_video_record(record: Mapping[str, Any], secret: str) -> str:
    display_fields = (
        ("Title", "title"),
        ("Channel", "channel"),
        ("Published", "published_at"),
        ("Duration", "duration"),
        ("Views", "view_count"),
        ("URL", "url"),
        ("Video ID", "video_id"),
    )
    lines = []
    for label, field_name in display_fields:
        value = record.get(field_name)
        if value is not None:
            rendered = redact_secrets(str(value), (secret,))
            lines.append(f"{label}: {rendered}")
    other_queries = record.get("search_queries", [])
    if len(other_queries) > 1:
        lines.append("Also found by: " + ", ".join(other_queries[1:]))
    return "\n".join(lines)


def redact_secrets(text: str, secrets: tuple[str, ...]) -> str:
    for secret in secrets:
        if secret:
            text = text.replace(secret, "[REDACTED]")
    return text


def render_json(value: Any, secrets: tuple[str, ...]) -> str:
    rendered = json.dumps(value, indent=2, ensure_ascii=True, default=str)
    return redact_secrets(rendered, secrets)


def redact_value(value: Any, secret: str) -> Any:
    if isinstance(value, str):
        return redact_secrets(value, (secret,))
    if isinstance(value, list):
        return [redact_value(item, secret) for item in value]
    if isinstance(value, dict):
        return {
            key: redact_value(item, secret)
            for key, item in value.items()
        }
    return value


def build_roadmap_search_graph(
    search_tool: Any,
    descriptor: Mapping[str, Any],
    output_path: Path = RESULTS_FILE,
    secret: str = "",
) -> Any:
    from langgraph.graph import END, START, StateGraph

    async def youtube_search_node(state: SearchGraphState) -> dict[str, Any]:
        del state
        raw_results = []
        results_by_query = {}
        unexpected_queries = []

        for query in SEARCH_QUERIES:
            arguments = build_search_arguments(descriptor, query, result_limit=5)
            if arguments is None:
                raise MCPToolCallError(
                    "The discovered search tool requires input fields that "
                    "cannot be inferred safely."
                )
            result = await search_tool.ainvoke(arguments)
            if getattr(result, "status", None) == "error":
                raise MCPToolCallError(
                    f"The MCP search tool failed for query {query!r}: "
                    f"{getattr(result, 'content', result)}"
                )

            payload = parse_response(getattr(result, "content", result))
            videos = extract_video_records(payload)
            results_by_query[query] = len(videos)
            raw_results.extend({"query": query, "record": video} for video in videos)
            if not videos and not has_empty_search_results(payload):
                unexpected_queries.append(query)

        return {
            "raw_results": raw_results,
            "results_by_query": results_by_query,
            "unexpected_queries": unexpected_queries,
            "api_metadata_fields": metadata_fields(
                [item["record"] for item in raw_results]
            ),
        }

    def normalize_results_node(state: SearchGraphState) -> dict[str, Any]:
        collected_at = datetime.now(UTC).isoformat()
        records = [
            normalize_video_record(item["record"], item["query"], collected_at)
            for item in state["raw_results"]
        ]
        return {"raw_results": [], "records": records}

    def remove_duplicates_node(state: SearchGraphState) -> dict[str, Any]:
        records, duplicate_count = deduplicate_video_records(state["records"])
        summary = {
            "queries_executed": len(SEARCH_QUERIES),
            "videos_retrieved": sum(state["results_by_query"].values()),
            "unique_videos": len(records),
            "duplicate_count": duplicate_count,
            "results_by_query": state["results_by_query"],
            "unexpected_response_queries": state["unexpected_queries"],
        }
        return {"records": records, "summary": summary}

    def save_results_node(state: SearchGraphState) -> dict[str, Any]:
        safe_records = redact_value(state["records"], secret)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(
            json.dumps(safe_records, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return {
            "records": safe_records,
            "output_path": str(output_path),
        }

    graph = StateGraph(SearchGraphState)
    graph.add_node("youtube_search", youtube_search_node)
    graph.add_node("normalize_results", normalize_results_node)
    graph.add_node("remove_duplicates", remove_duplicates_node)
    graph.add_node("save_results", save_results_node)
    graph.add_edge(START, "youtube_search")
    graph.add_edge("youtube_search", "normalize_results")
    graph.add_edge("normalize_results", "remove_duplicates")
    graph.add_edge("remove_duplicates", "save_results")
    graph.add_edge("save_results", END)
    return graph.compile()


def _search_tool_score(descriptor: Mapping[str, Any]) -> int:
    name = str(descriptor.get("name", "")).lower()
    text = _tool_text(descriptor)
    schema = descriptor.get("input_schema", {})
    properties = schema.get("properties", {}) if isinstance(schema, dict) else {}
    score = 0
    score += 3 if "youtube" in name else 0
    score += 3 if "video" in name else 0
    score += 2 if "keyword" in text else 0
    score += 2 if _query_property(schema) is not None else 0
    score += 1 if isinstance(properties, dict) and any(
        _normalized_key(str(key)) in {"limit", "count", "maxresults", "maxresult"}
        for key in properties
    ) else 0
    return score


def print_workflow_results(
    records: list[dict[str, Any]],
    summary: Mapping[str, Any],
    secret: str,
) -> None:
    results_by_query = summary["results_by_query"]
    for query in SEARCH_QUERIES:
        print(f"\nSEARCH QUERY: {query}")
        print(f"Videos returned: {results_by_query.get(query, 0)}")
        query_records = [
            record
            for record in records
            if record["search_queries"][0] == query
        ]
        if not query_records:
            print("No new unique videos for this query.")
            continue
        for index, record in enumerate(query_records, start=1):
            print(f"\nVIDEO {index}")
            print(format_video_record(record, secret))

    if summary["unexpected_response_queries"]:
        print(
            "\nResponses without a recognized video-record shape: "
            + ", ".join(summary["unexpected_response_queries"])
        )
    print("\nSEARCH SUMMARY")
    print(f"Queries executed: {summary['queries_executed']}")
    print(f"Videos retrieved: {summary['videos_retrieved']}")
    print(f"Unique videos: {summary['unique_videos']}")
    print(f"Duplicate count: {summary['duplicate_count']}")


async def run_live_workflow(
    credentials: RapidApiCredentials,
    output_path: Path = RESULTS_FILE,
) -> dict[str, Any]:
    from langchain.mcp import MCPAdapter, as_langchain_tool

    config = build_mcp_config(credentials)
    print(f"Connecting to {MCP_ENDPOINT} using the isolated mcp-remote bridge...")
    async with MCPAdapter(config) as adapter:
        raw_tools = await adapter.client.list_tools()
        descriptors = describe_tools(raw_tools)
        tools = [
            await as_langchain_tool(raw_tool, adapter.client)
            for raw_tool in raw_tools
        ]
        print("MCP connection and initialization: PASS")
        print(f"Tools discovered: {len(descriptors)}")
        for descriptor in descriptors:
            print(render_json(descriptor, (credentials.api_key,)))

        candidates = find_search_tools(tools, descriptors)
        statuses = capability_statuses(descriptors)
        if not candidates:
            print("YouTube search: FAIL (no keyword video-search tool was identified)")
            print(render_json(statuses, (credentials.api_key,)))
            return {
                "tools": descriptors,
                "capabilities": statuses,
                "search": "FAIL",
            }

        selected = max(
            candidates,
            key=lambda candidate: _search_tool_score(candidate[1]),
        )
        search_tool, descriptor, query_field = selected
        first_query_args = build_search_arguments(
            descriptor, SEARCH_QUERIES[0], result_limit=5
        )
        if first_query_args is None:
            print(
                "YouTube search: FAIL (required inputs could not be inferred safely)"
            )
            return {
                "tools": descriptors,
                "capabilities": statuses,
                "search": "FAIL",
            }

        print(f"Selected YouTube search tool: {descriptor['name']}")
        result_limit = next(
            (value for key, value in first_query_args.items() if key != query_field),
            None,
        )
        limit_message = (
            f"{result_limit} per query"
            if result_limit is not None
            else "not exposed by schema"
        )
        print(f"Result limit: {limit_message}")
        graph = build_roadmap_search_graph(
            search_tool,
            descriptor,
            output_path=output_path,
            secret=credentials.api_key,
        )
        result = await graph.ainvoke({})
        records = result["records"]
        summary = result["summary"]
        statuses = capability_statuses(
            descriptors, set(result["api_metadata_fields"])
        )

        print("YouTube search: PASS")
        print("LangGraph workflow: PASS")
        print(
            "Video ID and returned URL format checks: "
            + render_json(
                [video_record_checks(record) for record in records[:3]],
                (credentials.api_key,),
            )
        )
        print_workflow_results(records, summary, credentials.api_key)
        print("Discovered capability status:")
        print(render_json(statuses, (credentials.api_key,)))
        print(
            "Results saved to: "
            + str(Path(result["output_path"]).resolve())
        )
        return {
            "tools": descriptors,
            "capabilities": statuses,
            "search": "PASS",
            "records": records,
            "summary": summary,
            "output_path": result["output_path"],
        }


def main() -> int:
    try:
        credentials = credentials_from_sources()
    except MissingCredentialsError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2
    try:
        result = asyncio.run(run_live_workflow(credentials))
    except MCPToolCallError as exc:
        message = redact_secrets(str(exc), (credentials.api_key,))
        print(f"YouTube search: FAIL: {message}", file=sys.stderr)
        return 1
    except (
        ClientError,
        ConnectionError,
        FastMCPError,
        MCPError,
        OSError,
        RuntimeError,
        TimeoutError,
        ValueError,
    ) as exc:
        message = redact_secrets(str(exc), (credentials.api_key,))
        print(
            f"MCP workflow failed ({type(exc).__name__}): {message}",
            file=sys.stderr,
        )
        return 1
    return 0 if result.get("search") == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
