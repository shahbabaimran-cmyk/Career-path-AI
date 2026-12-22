"""Browser-based Google OAuth endpoints for YouTube caption access."""

from __future__ import annotations

import secrets
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from oauthlib.oauth2.rfc6749.errors import OAuth2Error
from requests.exceptions import RequestException
from starlette.responses import JSONResponse, RedirectResponse, Response

from services.market.youtube_oauth import (
    OAuthConfigurationError,
    YouTubeAuthorizationRequiredError,
    build_oauth_flow,
    save_oauth_credentials,
    youtube_oauth_status,
)


router = APIRouter(prefix="/auth/youtube", tags=["youtube-oauth"])
_STATE_COOKIE = "careerpath_youtube_oauth_state"
_STATE_TTL_SECONDS = 600
_STATE_COOKIE_PATH = "/auth/youtube"


def _clear_state_cookie(response: Response) -> Response:
    response.delete_cookie(
        _STATE_COOKIE,
        path=_STATE_COOKIE_PATH,
        httponly=True,
        samesite="lax",
    )
    return response


def _callback_error(status_code: int, message: str) -> Response:
    return _clear_state_cookie(
        JSONResponse({"detail": message}, status_code=status_code)
    )


@router.get("/authorize")
def begin_youtube_authorization(request: Request) -> RedirectResponse:
    state = secrets.token_urlsafe(32)
    try:
        flow = build_oauth_flow(state)
        authorization_url, returned_state = flow.authorization_url(
            access_type="offline",
            prompt="consent",
        )
    except OAuthConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if returned_state != state:
        raise HTTPException(
            status_code=500,
            detail="Google OAuth state could not be established.",
        )

    response = RedirectResponse(authorization_url, status_code=302)
    response.set_cookie(
        _STATE_COOKIE,
        state,
        max_age=_STATE_TTL_SECONDS,
        httponly=True,
        secure=request.url.scheme == "https",
        samesite="lax",
        path=_STATE_COOKIE_PATH,
    )
    return response


@router.get("/callback")
def finish_youtube_authorization(
    request: Request,
    state: str | None = None,
    code: str | None = None,
    error: str | None = None,
) -> Response:
    cookie_state = request.cookies.get(_STATE_COOKIE)
    if (
        not state
        or not cookie_state
        or not secrets.compare_digest(state, cookie_state)
    ):
            return _callback_error(
                400,
                "OAuth state validation failed; restart authorization.",
            )
    if error:
        return _callback_error(400, "Google OAuth consent was denied or canceled.")
    if not code:
        return _callback_error(
            400,
            "Google OAuth callback did not include an authorization code.",
        )

    try:
        flow = build_oauth_flow(state)
        token_response: dict[str, Any] = flow.fetch_token(code=code)
        save_oauth_credentials(flow.credentials, token_response)
    except OAuthConfigurationError as exc:
        return _callback_error(503, str(exc))
    except YouTubeAuthorizationRequiredError as exc:
        return _callback_error(400, str(exc))
    except (OAuth2Error, RequestException, ValueError) as exc:
        return _callback_error(
            502,
            f"Google OAuth token exchange failed ({type(exc).__name__}).",
        )

    scopes = flow.credentials.scopes or str(token_response.get("scope") or "").split()
    response = JSONResponse(
        {
            "status": "authorized",
            "message": "YouTube captions authorization was stored securely.",
            "scopes": scopes,
        }
    )
    return _clear_state_cookie(response)


@router.get("/status")
def youtube_authorization_status() -> dict[str, Any]:
    try:
        return youtube_oauth_status()
    except OAuthConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
