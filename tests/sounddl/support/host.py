"""In-memory Host Integration Contract implementations for tests."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from modules.sounddl.core.host import HostServices, LifecycleHook


class FakeClock:
    def __init__(self, initial: datetime | None = None) -> None:
        self._now = initial or datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)

    def now(self) -> datetime:
        return self._now

    def advance(self, seconds: float) -> None:
        self._now = self._now + timedelta(seconds=seconds)


class _RecordHandler(logging.Handler):
    def __init__(self) -> None:
        super().__init__(level=logging.DEBUG)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


class RecordingLoggerFactory:
    """Host logger factory returning isolated standard-library loggers."""

    def __init__(self) -> None:
        self._handler = _RecordHandler()
        self._loggers: dict[str, logging.Logger] = {}
        self.requested_names: list[str] = []

    def get_logger(self, name: str) -> logging.Logger:
        self.requested_names.append(name)
        logger = self._loggers.get(name)
        if logger is None:
            logger = logging.Logger(f"sounddl-test.{id(self)}.{name}", level=logging.DEBUG)
            logger.propagate = False
            logger.addHandler(self._handler)
            self._loggers[name] = logger
        return logger

    @property
    def records(self) -> list[logging.LogRecord]:
        return self._handler.records

    @property
    def messages(self) -> list[str]:
        return [record.getMessage() for record in self.records]


class FakeHostLifecycle:
    def __init__(self) -> None:
        self.startup_hooks: list[LifecycleHook] = []
        self.shutdown_hooks: list[LifecycleHook] = []

    def on_startup(self, callback: LifecycleHook) -> None:
        self.startup_hooks.append(callback)

    def on_shutdown(self, callback: LifecycleHook) -> None:
        self.shutdown_hooks.append(callback)

    async def run_startup(self) -> None:
        for hook in tuple(self.startup_hooks):
            await hook()

    async def run_shutdown(self) -> None:
        for hook in reversed(tuple(self.shutdown_hooks)):
            await hook()


@dataclass(slots=True)
class HostHarness:
    lifecycle: FakeHostLifecycle
    logging: RecordingLoggerFactory
    clock: FakeClock
    services: HostServices


def make_test_host() -> HostHarness:
    lifecycle = FakeHostLifecycle()
    logging_factory = RecordingLoggerFactory()
    clock = FakeClock()
    return HostHarness(
        lifecycle=lifecycle,
        logging=logging_factory,
        clock=clock,
        services=HostServices(
            lifecycle=lifecycle,
            logger_factory=logging_factory,
            clock=clock,
        ),
    )
