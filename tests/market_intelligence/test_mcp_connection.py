import json

import pytest

from testing_mcp import (
    MissingCredentialsError,
    RapidApiCredentials,
    build_mcp_config,
    credentials_from_sources,
)


def test_missing_api_key_fails_without_reading_a_dotenv_file() -> None:
    with pytest.raises(MissingCredentialsError, match="RAPIDAPI_API_KEY"):
        credentials_from_sources(environ={}, dotenv_path=None)


def test_process_environment_overrides_dotenv_values() -> None:
    credentials = credentials_from_sources(
        environ={
            "RAPIDAPI_API_KEY": "new-key",
            "RAPIDAPI_API_HOST": "youtube138.p.rapidapi.com",
        },
        dotenv_path=None,
    )

    assert credentials.api_key == "new-key"
    assert credentials.api_host == "youtube138.p.rapidapi.com"


def test_mcp_config_keeps_key_out_of_command_arguments() -> None:
    credentials = RapidApiCredentials(
        api_host="youtube138.p.rapidapi.com",
        api_key="test-key-do-not-print",
    )

    server = build_mcp_config(credentials)["mcpServers"]["rapidapi_youtube"]

    assert "test-key-do-not-print" not in json.dumps(server["args"])
    assert any("${RAPIDAPI_API_KEY}" in arg for arg in server["args"])
    assert server["env"]["RAPIDAPI_API_KEY"] == credentials.api_key
