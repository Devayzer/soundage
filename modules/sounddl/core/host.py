"""Host Integration Contract for the foundation phase.

SoundDL never creates its own web server, database, auth system or logging
configuration. It receives host-owned services through :class:`HostServices`.
The real Soundage host was not present in the repository when this phase was
implemented, so these protocols are the confirmed boundary; production
adapters belong to Soundage and are written after its code is available.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from .clock import Clock
from .secret_store import SecretStore

LifecycleHook = Callable[[], Awaitable[None]]


@runtime_checkable
class HostLifecycle(Protocol):
    """Registers coroutine callbacks with the host's application lifespan."""

    def on_startup(self, callback: LifecycleHook) -> None:
        """Register a callback to run when the host application starts."""
        ...

    def on_shutdown(self, callback: LifecycleHook) -> None:
        """Register a callback to run when the host application shuts down."""
        ...


@runtime_checkable
class HostLoggerFactory(Protocol):
    """Returns loggers configured by Soundage."""

    def get_logger(self, name: str) -> logging.Logger:
        """Return a host-configured logger for the given dotted name."""
        ...


@dataclass(frozen=True, slots=True)
class HostServices:
    """The host-owned services consumed by the foundation.

    Additional ports (auth, routing, database, Library, secret storage) are
    introduced together with the phases that consume them. Keeping this
    object small avoids inventing incompatible host APIs before the real
    Soundage codebase is available.
    """

    lifecycle: HostLifecycle
    logger_factory: HostLoggerFactory | None = None
    clock: Clock | None = None
    secret_store: SecretStore | None = None
