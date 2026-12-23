"""Spotify concurrency limiting and retry timing helpers."""

from __future__ import annotations

import asyncio
import math
import random
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime


class SpotifyRateLimiter:
    """Bounds the number of in-flight Spotify requests for one client."""

    __slots__ = ("_max_concurrent", "_semaphore")

    def __init__(self, max_concurrent: int) -> None:
        if max_concurrent < 1:
            raise ValueError("max_concurrent must be at least 1")
        self._max_concurrent = max_concurrent
        self._semaphore = asyncio.Semaphore(max_concurrent)

    @property
    def max_concurrent(self) -> int:
        return self._max_concurrent

    @asynccontextmanager
    async def slot(self) -> AsyncIterator[None]:
        async with self._semaphore:
            yield


def parse_retry_after(value: str | None, *, now: datetime | None = None) -> float | None:
    """Parse a Retry-After value (seconds or HTTP-date) into non-negative seconds."""
    if value is None:
        return None
    text = value.strip()
    if not text:
        return None
    try:
        seconds = float(text)
    except ValueError:
        try:
            target = parsedate_to_datetime(text)
        except (TypeError, ValueError):
            return None
        if target.tzinfo is None:
            target = target.replace(tzinfo=timezone.utc)
        current = now or datetime.now(timezone.utc)
        return max(0.0, (target - current).total_seconds())
    if not math.isfinite(seconds):
        return None
    return max(0.0, seconds)


def backoff_delay(
    retry_number: int,
    *,
    base_delay: float = 0.5,
    max_delay: float = 8.0,
    retry_after: float | None = None,
    rng: random.Random | None = None,
) -> float:
    """Return a delay: Retry-After verbatim, otherwise exponential with jitter."""
    if retry_after is not None:
        return max(0.0, retry_after)
    exponent = max(0, retry_number)
    delay = float(min(max_delay, base_delay * float(2**exponent)))
    if rng is None:
        return delay
    # Equal jitter: half of the window is fixed and half is random.
    return delay * (0.5 + 0.5 * rng.random())
