"""Exception hierarchy and stable, non-localized error codes for SoundDL."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any


class SoundDLError(Exception):
    """Base class for every expected SoundDL error.

    ``code`` is a stable machine-readable identifier. ``message`` must be safe
    to show to a user or write to a log: it must never contain credentials or
    other secret values. Structured, safe context belongs in ``details``.
    """

    code: str = "sounddl_error"

    def __init__(
        self,
        message: str,
        *,
        details: Mapping[str, Any] | None = None,
    ) -> None:
        if not message:
            raise ValueError("SoundDLError message must not be empty")
        self.message = message
        self.details: dict[str, Any] = dict(details) if details is not None else {}
        super().__init__(message)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable, safe representation of the error."""
        return {
            "code": self.code,
            "message": self.message,
            "details": dict(self.details),
        }


# Configuration -----------------------------------------------------------


class ConfigurationError(SoundDLError):
    """Base class for configuration loading and validation failures."""

    code = "configuration_error"


class ConfigFileNotFoundError(ConfigurationError):
    code = "config_file_not_found"


class ConfigParseError(ConfigurationError):
    code = "config_parse_error"


class ConfigValidationError(ConfigurationError):
    code = "config_validation_error"


class ConfigEnvironmentError(ConfigurationError):
    code = "config_missing_environment_variable"


# Lifecycle ---------------------------------------------------------------


class LifecycleError(SoundDLError):
    """Base class for module lifecycle failures."""

    code = "lifecycle_error"


class InvalidLifecycleTransitionError(LifecycleError):
    code = "invalid_lifecycle_transition"


class ModuleDisabledError(LifecycleError):
    code = "module_disabled"


# Providers ---------------------------------------------------------------


class ProviderError(SoundDLError):
    """Base class for provider registry failures."""

    code = "provider_error"


class InvalidProviderError(ProviderError):
    code = "invalid_provider"


class ProviderAlreadyRegisteredError(ProviderError):
    code = "provider_already_registered"


class ProviderNotFoundError(ProviderError):
    code = "provider_not_found"


class ProviderCapabilityError(ProviderError):
    code = "provider_capability_error"
