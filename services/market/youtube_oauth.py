"""Google OAuth and encrypted local token storage for YouTube captions."""

from __future__ import annotations

import json
import os
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet, InvalidToken
from google.auth.exceptions import RefreshError, TransportError
from google.auth.transport.requests import Request as GoogleAuthRequest
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow


YOUTUBE_CAPTIONS_SCOPE = "https://www.googleapis.com/auth/youtube.force-ssl"
DEFAULT_REDIRECT_URI = "http://localhost:8000/auth/youtube/callback"
GOOGLE_TOKEN_URI = "https://oauth2.googleapis.com/token"
_DEFAULT_DB_PATH = (
    Path(__file__).resolve().parents[2] / "data" / "youtube_oauth.sqlite3"
)


class OAuthConfigurationError(RuntimeError):
    """OAuth credentials or token encryption configuration is incomplete."""


class YouTubeAuthorizationRequiredError(RuntimeError):
    """The stored YouTube grant is missing, expired, or needs renewed consent."""


def _client_credentials() -> tuple[str, str, str]:
    client_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    client_secret = os.getenv("GOOGLE_CLIENT_SECRET", "").strip()
    redirect_uri = os.getenv("GOOGLE_REDIRECT_URI", DEFAULT_REDIRECT_URI).strip()
    if not client_id or not client_secret:
        raise OAuthConfigurationError(
            "GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET must be configured."
        )
    if not redirect_uri:
        raise OAuthConfigurationError("GOOGLE_REDIRECT_URI must not be empty.")
    return client_id, client_secret, redirect_uri


def _fernet() -> Fernet:
    key = os.getenv("YOUTUBE_TOKEN_ENCRYPTION_KEY", "").strip()
    if not key:
        raise OAuthConfigurationError(
            "YOUTUBE_TOKEN_ENCRYPTION_KEY is required for secure token storage."
        )
    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as exc:
        raise OAuthConfigurationError(
            "YOUTUBE_TOKEN_ENCRYPTION_KEY must be a valid Fernet key."
        ) from exc


def build_oauth_flow(state: str) -> Flow:
    client_id, client_secret, redirect_uri = _client_credentials()
    _fernet()
    client_config = {
        "web": {
            "client_id": client_id,
            "client_secret": client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": GOOGLE_TOKEN_URI,
            "redirect_uris": [redirect_uri],
        }
    }
    flow = Flow.from_client_config(
        client_config,
        scopes=[YOUTUBE_CAPTIONS_SCOPE],
        state=state,
    )
    flow.redirect_uri = redirect_uri
    return flow


def _database_path() -> Path:
    configured_path = os.getenv("YOUTUBE_TOKEN_DB_PATH", "").strip()
    return Path(configured_path).expanduser() if configured_path else _DEFAULT_DB_PATH


def _connect() -> sqlite3.Connection:
    path = _database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=10)
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS youtube_oauth_tokens (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            encrypted_tokens TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    connection.commit()
    return connection


def _write_tokens(tokens: dict[str, Any]) -> None:
    encrypted = _fernet().encrypt(
        json.dumps(tokens, separators=(",", ":")).encode("utf-8")
    ).decode("ascii")
    connection = _connect()
    try:
        connection.execute(
            """
            INSERT INTO youtube_oauth_tokens (id, encrypted_tokens, updated_at)
            VALUES (1, ?, datetime('now'))
            ON CONFLICT(id) DO UPDATE SET
                encrypted_tokens = excluded.encrypted_tokens,
                updated_at = excluded.updated_at
            """,
            (encrypted,),
        )
        connection.commit()
    except sqlite3.Error:
        connection.rollback()
        raise
    finally:
        connection.close()


def _read_tokens() -> dict[str, Any] | None:
    connection = _connect()
    try:
        row = connection.execute(
            "SELECT encrypted_tokens FROM youtube_oauth_tokens WHERE id = 1"
        ).fetchone()
    finally:
        connection.close()
    if row is None:
        return None

    try:
        decrypted = _fernet().decrypt(row[0].encode("ascii"))
        tokens = json.loads(decrypted)
    except (InvalidToken, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise OAuthConfigurationError(
            "Stored YouTube tokens cannot be decrypted; verify the encryption key."
        ) from exc
    if not isinstance(tokens, dict):
        raise OAuthConfigurationError("Stored YouTube token data is invalid.")
    return tokens


def save_oauth_credentials(
    credentials: Credentials,
    token_response: dict[str, Any],
) -> None:
    _client_credentials()
    refresh_token = credentials.refresh_token or token_response.get("refresh_token")
    if not credentials.token or not refresh_token:
        raise YouTubeAuthorizationRequiredError(
            "Google did not return an offline refresh token; authorize again with consent."
        )
    reported_scopes = token_response.get("scope")
    scopes = (
        str(reported_scopes).split()
        if reported_scopes
        else list(credentials.scopes or [])
    )
    if YOUTUBE_CAPTIONS_SCOPE not in scopes:
        raise YouTubeAuthorizationRequiredError(
            "Google did not grant the required YouTube captions scope."
        )

    expires_at = (
        credentials.expiry.timestamp()
        if credentials.expiry is not None
        else time.time() + int(token_response.get("expires_in", 3600))
    )
    _write_tokens(
        {
            "access_token": credentials.token,
            "refresh_token": refresh_token,
            "expires_at": expires_at,
            "scopes": scopes,
        }
    )


def get_youtube_access_token() -> str:
    tokens = _read_tokens()
    if tokens is None:
        raise YouTubeAuthorizationRequiredError(
            "Authorize YouTube captions at /auth/youtube/authorize first."
        )
    if YOUTUBE_CAPTIONS_SCOPE not in tokens.get("scopes", []):
        raise YouTubeAuthorizationRequiredError(
            "The stored Google grant does not include YouTube captions access."
        )

    access_token = tokens.get("access_token")
    expires_at = float(tokens.get("expires_at") or 0)
    if isinstance(access_token, str) and expires_at > time.time() + 60:
        return access_token

    refresh_token = tokens.get("refresh_token")
    if not isinstance(refresh_token, str) or not refresh_token:
        raise YouTubeAuthorizationRequiredError(
            "The Google grant has expired and has no refresh token; authorize again."
        )
    client_id, client_secret, _ = _client_credentials()
    credentials = Credentials(
        token=access_token,
        refresh_token=refresh_token,
        token_uri=GOOGLE_TOKEN_URI,
        client_id=client_id,
        client_secret=client_secret,
        scopes=tokens["scopes"],
        expiry=datetime.fromtimestamp(expires_at, tz=timezone.utc),
    )
    try:
        credentials.refresh(GoogleAuthRequest())
    except (RefreshError, TransportError) as exc:
        raise YouTubeAuthorizationRequiredError(
            "Google token refresh failed; authorize YouTube captions again."
        ) from exc

    tokens.update(
        {
            "access_token": credentials.token,
            "refresh_token": credentials.refresh_token or refresh_token,
            "expires_at": (
                credentials.expiry.timestamp()
                if credentials.expiry is not None
                else time.time() + 3600
            ),
        }
    )
    _write_tokens(tokens)
    if not credentials.token:
        raise YouTubeAuthorizationRequiredError(
            "Google token refresh returned no access token."
        )
    return credentials.token


def youtube_oauth_status() -> dict[str, Any]:
    configured = True
    try:
        _client_credentials()
        _fernet()
    except OAuthConfigurationError:
        configured = False

    tokens = _read_tokens()
    scopes = tokens.get("scopes", []) if tokens else []
    return {
        "configured": configured,
        "authorized": tokens is not None and YOUTUBE_CAPTIONS_SCOPE in scopes,
        "scopes": scopes,
        "expires_at": tokens.get("expires_at") if tokens else None,
    }
