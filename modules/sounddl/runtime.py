"""SoundDL runtime lifecycle (the module's Core Manager for this phase)."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from enum import StrEnum

from .config.provider_settings import ProviderSettings
from .config.settings import SoundDLSettings
from .core.clock import Clock
from .core.errors import InvalidLifecycleTransitionError, ModuleDisabledError
from .providers.registry import ProviderRegistry


class RuntimeState(StrEnum):
    CREATED = "created"
    STARTING = "starting"
    RUNNING = "running"
    STOPPING = "stopping"
    STOPPED = "stopped"


class SoundDLRuntime:
    """Owns the module lifecycle and foundation-level components.

    The foundation starts no background workers or network clients. Later
    phases extend this class to start their runners in ``start`` and to stop
    them in reverse order in ``stop``. The lifecycle itself is complete:
    one successful start per runtime instance, idempotent stop after a stop,
    and explicit errors for invalid transitions.
    """

    def __init__(
        self,
        *,
        settings: SoundDLSettings,
        provider_settings: ProviderSettings,
        registry: ProviderRegistry,
        logger: logging.Logger,
        clock: Clock,
    ) -> None:
        self._settings = settings
        self._provider_settings = provider_settings
        self._registry = registry
        self._logger = logger
        self._clock = clock
        self._state = RuntimeState.CREATED
        self._started_at: datetime | None = None
        self._stopped_at: datetime | None = None
        self._lock = asyncio.Lock()

    @property
    def settings(self) -> SoundDLSettings:
        return self._settings

    @property
    def provider_settings(self) -> ProviderSettings:
        return self._provider_settings

    @property
    def providers(self) -> ProviderRegistry:
        return self._registry

    @property
    def logger(self) -> logging.Logger:
        return self._logger

    @property
    def state(self) -> RuntimeState:
        return self._state

    @property
    def is_running(self) -> bool:
        return self._state is RuntimeState.RUNNING

    @property
    def started_at(self) -> datetime | None:
        return self._started_at

    @property
    def stopped_at(self) -> datetime | None:
        return self._stopped_at

    async def start(self) -> None:
        """Start the module; each runtime instance can be started once."""
        async with self._lock:
            if self._state is not RuntimeState.CREATED:
                raise InvalidLifecycleTransitionError(
                    f"Cannot start SoundDL from state {self._state.value!r}",
                    details={"action": "start", "state": self._state.value},
                )
            if not self._settings.main.enabled:
                raise ModuleDisabledError(
                    "SoundDL is disabled by configuration",
                    details={"action": "start"},
                )
            self._state = RuntimeState.STARTING
            self._started_at = self._clock.now()
            self._state = RuntimeState.RUNNING
            self._logger.info("SoundDL runtime started")

    async def stop(self) -> None:
        """Stop the runtime gracefully. Stopping an already stopped runtime is a no-op."""
        async with self._lock:
            if self._state is RuntimeState.STOPPED:
                return
            if self._state is not RuntimeState.RUNNING:
                raise InvalidLifecycleTransitionError(
                    f"Cannot stop SoundDL from state {self._state.value!r}",
                    details={"action": "stop", "state": self._state.value},
                )
            self._state = RuntimeState.STOPPING
            self._stopped_at = self._clock.now()
            self._state = RuntimeState.STOPPED
            self._logger.info("SoundDL runtime stopped")
