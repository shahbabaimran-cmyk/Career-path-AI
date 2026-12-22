"""Process-local cache for fresh market snapshots."""

from __future__ import annotations

import threading

from app.agent_schemas import CareerTrack, MarketProfile
from agents.market_intelligence import MarketSourceError, collect_market_profile
from services.market.market_dataset import get_latest_market_dataset
from services.market.market_profile_adapter import market_profile_from_dataset

_PROFILES: dict[CareerTrack, MarketProfile] = {}
_CACHE_LOCK = threading.RLock()
_TRACK_LOCKS = {track: threading.Lock() for track in CareerTrack}


def get_cached_market_profile(track: CareerTrack) -> MarketProfile | None:
    with _CACHE_LOCK:
        profile = _PROFILES.get(track)
    if profile is not None:
        return profile

    snapshot = get_latest_market_dataset()
    if snapshot is None:
        return None
    profile = market_profile_from_dataset(snapshot, track)
    with _CACHE_LOCK:
        return _PROFILES.setdefault(track, profile)


def cache_market_dataset_profiles(
    snapshot: dict,
) -> list[MarketProfile]:
    with _CACHE_LOCK:
        existing_profiles = dict(_PROFILES)
    profiles = [
        market_profile_from_dataset(snapshot, track, existing_profiles.get(track))
        for track in CareerTrack
    ]
    with _CACHE_LOCK:
        _PROFILES.update({profile.career_track: profile for profile in profiles})
    return profiles


def refresh_cached_market_profile(track: CareerTrack) -> MarketProfile:
    with _TRACK_LOCKS[track]:
        profile = collect_market_profile(track)
        with _CACHE_LOCK:
            _PROFILES[track] = profile
        return profile


def refresh_all_market_profiles() -> tuple[list[MarketProfile], dict[CareerTrack, str]]:
    profiles: list[MarketProfile] = []
    errors: dict[CareerTrack, str] = {}
    for track in CareerTrack:
        try:
            profiles.append(refresh_cached_market_profile(track))
        except MarketSourceError as exc:
            errors[track] = str(exc)
    return profiles, errors
