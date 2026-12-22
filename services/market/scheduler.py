"""Background refresh loop for both supported career tracks."""

from __future__ import annotations

import asyncio
import logging
import os
from datetime import UTC, datetime

from services.market.cache import get_cached_market_profile, refresh_cached_market_profile
from agents.market_intelligence import MarketSourceError
from app.agent_schemas import CareerTrack


LOGGER = logging.getLogger(__name__)


def _refresh_interval_seconds() -> int:
    try:
        hours = int(os.getenv("MARKET_REFRESH_INTERVAL_HOURS", "24"))
    except ValueError as exc:
        raise ValueError("MARKET_REFRESH_INTERVAL_HOURS must be a positive integer.") from exc
    if hours <= 0:
        raise ValueError("MARKET_REFRESH_INTERVAL_HOURS must be a positive integer.")
    return hours * 60 * 60


async def run_market_refresh_scheduler() -> None:
    """Refresh missing/stale profiles on startup and at the configured interval."""
    interval_seconds = _refresh_interval_seconds()
    while True:
        for track in CareerTrack:
            profile = get_cached_market_profile(track)
            is_stale = (
                profile is None
                or (datetime.now(UTC) - profile.collected_at).total_seconds()
                >= interval_seconds
            )
            if not is_stale:
                continue
            try:
                await asyncio.to_thread(refresh_cached_market_profile, track)
            except MarketSourceError:
                LOGGER.exception("Scheduled Pakistan market refresh failed for %s.", track.value)
        await asyncio.sleep(interval_seconds)
