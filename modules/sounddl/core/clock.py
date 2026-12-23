"""Clock abstraction used by lifecycle code and, later, background workers."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Protocol, runtime_checkable


@runtime_checkable
class Clock(Protocol):
    """Source of the current time."""

    def now(self) -> datetime:
        """Return the current time as a timezone-aware UTC datetime."""
        ...


class SystemClock:
    """Default clock backed by the standard library."""

    __slots__ = ()

    def now(self) -> datetime:
        return datetime.now(timezone.utc)
