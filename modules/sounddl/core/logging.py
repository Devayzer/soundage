"""SoundDL logging adapter using the host's logger factory when available."""

from __future__ import annotations

import logging

from .host import HostLoggerFactory
from .redaction import RedactingFilter


class SoundDLLoggerFactory:
    """Creates namespaced loggers and attaches credential redaction.

    A host factory preserves Soundage's handlers, formatters and levels. If
    no host factory is available (for example in isolated tests), standard
    library loggers are used with no handlers configured by SoundDL.
    """

    __slots__ = ("_host_factory", "_namespace")

    def __init__(
        self,
        host_factory: HostLoggerFactory | None = None,
        *,
        namespace: str = "sounddl",
    ) -> None:
        self._host_factory = host_factory
        self._namespace = namespace

    def get_logger(self, component: str | None = None) -> logging.Logger:
        if component is None:
            name = self._namespace
        else:
            parts = component.split(".")
            if not all(part.isidentifier() for part in parts):
                raise ValueError(f"Invalid logger component: {component!r}")
            name = f"{self._namespace}.{component}"
        if self._host_factory is not None:
            logger = self._host_factory.get_logger(name)
        else:
            logger = logging.getLogger(name)
        if not any(isinstance(item, RedactingFilter) for item in logger.filters):
            logger.addFilter(RedactingFilter())
        return logger
