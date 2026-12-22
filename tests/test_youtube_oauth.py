import sqlite3
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
import pytest

from app.main import app
from services.market import youtube_oauth
from services.market.youtube_oauth import (
    DEFAULT_REDIRECT_URI,
    YOUTUBE_CAPTIONS_SCOPE,
    build_oauth_flow,
    get_youtube_access_token,
    save_oauth_credentials,
)


def _configure_oauth(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "client-id.apps.googleusercontent.com")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "client-secret")
    monkeypatch.setenv("GOOGLE_REDIRECT_URI", DEFAULT_REDIRECT_URI)
    monkeypatch.setenv(
        "YOUTUBE_TOKEN_ENCRYPTION_KEY",
        Fernet.generate_key().decode("ascii"),
    )
    monkeypatch.setenv("YOUTUBE_TOKEN_DB_PATH", str(tmp_path / "oauth.sqlite3"))


def test_oauth_flow_uses_exact_redirect_and_only_caption_scope(
    monkeypatch,
    tmp_path,
) -> None:
    _configure_oauth(monkeypatch, tmp_path)

    flow = build_oauth_flow("state-value")
    authorization_url, returned_state = flow.authorization_url(
        access_type="offline",
        prompt="consent",
    )
    query = parse_qs(urlparse(authorization_url).query)

    assert returned_state == "state-value"
    assert query["redirect_uri"] == [DEFAULT_REDIRECT_URI]
    assert query["scope"] == [YOUTUBE_CAPTIONS_SCOPE]
    assert query["access_type"] == ["offline"]
    assert query["prompt"] == ["consent"]


def test_authorize_route_sets_http_only_state_and_redirects(
    monkeypatch,
    tmp_path,
) -> None:
    _configure_oauth(monkeypatch, tmp_path)

    response = TestClient(app).get(
        "/auth/youtube/authorize",
        follow_redirects=False,
    )

    assert response.status_code == 302
    assert urlparse(response.headers["location"]).hostname == "accounts.google.com"
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert "careerpath_youtube_oauth_state=" in cookie
    assert "access_token" not in response.text


@pytest.mark.parametrize(
    "missing_setting",
    [
        "GOOGLE_CLIENT_ID",
        "GOOGLE_CLIENT_SECRET",
        "YOUTUBE_TOKEN_ENCRYPTION_KEY",
    ],
)
def test_authorize_requires_client_credentials_and_encryption_key(
    monkeypatch,
    tmp_path,
    missing_setting,
) -> None:
    _configure_oauth(monkeypatch, tmp_path)
    monkeypatch.delenv(missing_setting)

    response = TestClient(app).get(
        "/auth/youtube/authorize",
        follow_redirects=False,
    )

    assert response.status_code == 503
    assert missing_setting in response.json()["detail"]


def test_callback_rejects_missing_or_mismatched_state(monkeypatch, tmp_path) -> None:
    _configure_oauth(monkeypatch, tmp_path)
    client = TestClient(app)
    client.get("/auth/youtube/authorize", follow_redirects=False)

    response = client.get(
        "/auth/youtube/callback",
        params={"state": "not-the-cookie-state", "code": "authorization-code"},
    )

    assert response.status_code == 400
    assert "state validation failed" in response.json()["detail"]
    assert "max-age=0" in response.headers.get("set-cookie", "").lower()


def test_callback_persists_encrypted_tokens_without_returning_them(
    monkeypatch,
    tmp_path,
) -> None:
    _configure_oauth(monkeypatch, tmp_path)
    received_codes = []

    class FakeFlow:
        credentials = SimpleNamespace(
            token="sensitive-access-token",
            refresh_token="sensitive-refresh-token",
            expiry=datetime.now(timezone.utc) + timedelta(hours=1),
            scopes=[YOUTUBE_CAPTIONS_SCOPE],
        )

        def __init__(self, state):
            self.state = state

        def authorization_url(self, **options):
            assert options == {"access_type": "offline", "prompt": "consent"}
            return "https://accounts.google.com/o/oauth2/auth", self.state

        def fetch_token(self, *, code):
            received_codes.append(code)
            return {"scope": YOUTUBE_CAPTIONS_SCOPE}

    monkeypatch.setattr(
        "app.youtube_oauth_api.build_oauth_flow",
        lambda state: FakeFlow(state),
    )
    client = TestClient(app)
    client.get("/auth/youtube/authorize", follow_redirects=False)
    state = client.cookies["careerpath_youtube_oauth_state"]

    response = client.get(
        "/auth/youtube/callback",
        params={"state": state, "code": "one-time-code"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "authorized"
    assert response.json()["scopes"] == [YOUTUBE_CAPTIONS_SCOPE]
    assert "sensitive-access-token" not in response.text
    assert "sensitive-refresh-token" not in response.text
    assert received_codes == ["one-time-code"]
    assert get_youtube_access_token() == "sensitive-access-token"

    connection = sqlite3.connect(tmp_path / "oauth.sqlite3")
    try:
        ciphertext = connection.execute(
            "SELECT encrypted_tokens FROM youtube_oauth_tokens"
        ).fetchone()[0]
    finally:
        connection.close()
    assert "sensitive-access-token" not in ciphertext
    assert "sensitive-refresh-token" not in ciphertext

    status = client.get("/auth/youtube/status")
    assert status.status_code == 200
    assert status.json()["authorized"] is True
    assert "sensitive-access-token" not in status.text
    assert "sensitive-refresh-token" not in status.text


def test_expired_access_token_is_refreshed_and_persisted(
    monkeypatch,
    tmp_path,
) -> None:
    _configure_oauth(monkeypatch, tmp_path)
    credentials = SimpleNamespace(
        token="expired-access-token",
        refresh_token="usable-refresh-token",
        expiry=datetime.now(timezone.utc) - timedelta(minutes=5),
        scopes=[YOUTUBE_CAPTIONS_SCOPE],
    )
    save_oauth_credentials(
        credentials,
        {"scope": YOUTUBE_CAPTIONS_SCOPE},
    )
    refresh_calls = []

    def fake_refresh(self, request):
        refresh_calls.append(request)
        self.token = "refreshed-access-token"
        self.expiry = datetime.now(timezone.utc) + timedelta(hours=1)

    monkeypatch.setattr(youtube_oauth.Credentials, "refresh", fake_refresh)

    assert get_youtube_access_token() == "refreshed-access-token"
    assert get_youtube_access_token() == "refreshed-access-token"
    assert len(refresh_calls) == 1
