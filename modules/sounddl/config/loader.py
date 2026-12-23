"""INI loading, environment expansion and validation for SoundDL settings."""

from __future__ import annotations

import configparser
import os
import re
from collections.abc import Mapping
from pathlib import Path

from pydantic import BaseModel, ValidationError

from ..core.errors import (
    ConfigEnvironmentError,
    ConfigFileNotFoundError,
    ConfigParseError,
    ConfigValidationError,
    ConfigurationError,
)
from .provider_settings import (
    DirectProviderSettings,
    ProviderSettings,
    SoundCloudProviderSettings,
    SpotifyProviderSettings,
    YouTubeProviderSettings,
)
from .settings import (
    AudioSettings,
    DownloadSettings,
    LibrarySettings,
    MainSettings,
    MatchingSettings,
    MetadataSettings,
    QueueSettings,
    SearchSettings,
    SoundDLSettings,
    StorageSettings,
    WebSocketSettings,
)

_ENV_TOKEN_RE = re.compile(r"\$\{(?P<name>[A-Za-z_][A-Za-z0-9_]*)\}")
_PROJECT_ROOT = Path(__file__).resolve().parents[3]
_DEFAULT_CONFIG_PATH = _PROJECT_ROOT / "config" / "sounddl.ini"
_DEFAULT_PROVIDERS_CONFIG_PATH = _PROJECT_ROOT / "config" / "sounddl.providers.ini"

_GENERAL_MODELS: dict[str, type[BaseModel]] = {
    "main": MainSettings,
    "search": SearchSettings,
    "queue": QueueSettings,
    "download": DownloadSettings,
    "audio": AudioSettings,
    "metadata": MetadataSettings,
    "storage": StorageSettings,
    "library": LibrarySettings,
    "matching": MatchingSettings,
    "websocket": WebSocketSettings,
}

_PROVIDER_MODELS: dict[str, type[BaseModel]] = {
    "spotify": SpotifyProviderSettings,
    "direct": DirectProviderSettings,
    "youtube": YouTubeProviderSettings,
    "soundcloud": SoundCloudProviderSettings,
}


def _read_ini(path: Path) -> configparser.ConfigParser:
    if not path.is_file():
        raise ConfigFileNotFoundError(
            f"Configuration file not found: {path}",
            details={"path": str(path)},
        )
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise ConfigurationError(
            f"Unable to read configuration file: {path}",
            details={"path": str(path)},
        ) from exc
    parser = configparser.ConfigParser(interpolation=None, strict=True)
    try:
        parser.read_string(text, source=str(path))
    except configparser.Error as exc:
        raise ConfigParseError(
            f"Invalid INI syntax in {path.name}",
            details={"path": str(path)},
        ) from exc
    return parser


def _validation_errors(exc: ValidationError) -> list[dict[str, str]]:
    errors: list[dict[str, str]] = []
    for item in exc.errors():
        loc = ".".join(str(part) for part in item.get("loc", ()))
        errors.append(
            {
                "loc": loc,
                "msg": str(item.get("msg", "Invalid value")),
                "type": str(item.get("type", "value_error")),
            }
        )
    return errors


def _expand_environment(
    text: str,
    environ: Mapping[str, str],
    *,
    strict: bool,
    missing: list[str],
) -> str:
    def replace(match: re.Match[str]) -> str:
        name = match.group("name")
        if name in environ:
            return environ[name]
        if strict:
            missing.append(name)
            return ""
        return ""

    return _ENV_TOKEN_RE.sub(replace, text)


def _resolve_path(
    explicit: str | os.PathLike[str] | None,
    *,
    environ: Mapping[str, str],
    env_var: str,
    default: Path,
) -> Path | None:
    if explicit is not None:
        return Path(explicit)
    configured = environ.get(env_var)
    if configured:
        return Path(configured)
    return default if default.is_file() else None


def _parse_into_payload(
    parser: configparser.ConfigParser,
    models: Mapping[str, type[BaseModel]],
    *,
    environ: Mapping[str, str],
    strict_env: bool,
    missing_env: list[str],
) -> dict[str, dict[str, str]]:
    errors: list[dict[str, str]] = []

    if parser.defaults():
        errors.append(
            {
                "loc": "DEFAULT",
                "msg": "The [DEFAULT] section is not supported",
                "type": "unknown_section",
            }
        )

    unknown_sections = [name for name in parser.sections() if name not in models]
    for name in unknown_sections:
        errors.append(
            {
                "loc": name,
                "msg": "Unknown configuration section",
                "type": "unknown_section",
            }
        )

    payload: dict[str, dict[str, str]] = {}
    for section in parser.sections():
        if section not in models:
            continue
        allowed = set(models[section].model_fields)
        allowed.update(
            field.alias
            for field in models[section].model_fields.values()
            if field.alias is not None
        )
        values: dict[str, str] = {}
        for option, raw_value in parser.items(section, raw=True):
            if option not in allowed:
                errors.append(
                    {
                        "loc": f"{section}.{option}",
                        "msg": "Unknown configuration option",
                        "type": "extra_forbidden",
                    }
                )
                continue
            values[option] = _expand_environment(
                raw_value,
                environ,
                strict=strict_env,
                missing=missing_env,
            )
        payload[section] = values

    if missing_env:
        names = sorted(set(missing_env))
        raise ConfigEnvironmentError(
            "Missing environment variables required by configuration: "
            + ", ".join(names),
            details={"variables": names},
        )
    if errors:
        raise ConfigValidationError(
            "Unknown configuration entries found",
            details={"errors": errors},
        )
    return payload


def load_settings(
    path: str | os.PathLike[str] | None = None,
    *,
    environ: Mapping[str, str] | None = None,
) -> SoundDLSettings:
    """Load and validate ``sounddl.ini``.

    An explicit missing path (or ``SOUNDDL_CONFIG`` pointing to a missing
    file) raises :class:`ConfigFileNotFoundError`. If no file is found and
    the path was not explicitly configured, documented defaults are used.
    """
    env = os.environ if environ is None else environ
    resolved = _resolve_path(
        path,
        environ=env,
        env_var="SOUNDDL_CONFIG",
        default=_DEFAULT_CONFIG_PATH,
    )
    if resolved is None:
        return SoundDLSettings()
    parser = _read_ini(resolved)
    missing_env: list[str] = []
    payload = _parse_into_payload(
        parser,
        _GENERAL_MODELS,
        environ=env,
        strict_env=True,
        missing_env=missing_env,
    )
    try:
        return SoundDLSettings.model_validate(payload)
    except ValidationError as exc:
        raise ConfigValidationError(
            "SoundDL configuration validation failed",
            details={"errors": _validation_errors(exc)},
        ) from exc


def load_provider_settings(
    path: str | os.PathLike[str] | None = None,
    *,
    environ: Mapping[str, str] | None = None,
) -> ProviderSettings:
    """Load and validate ``sounddl.providers.ini``.

    Missing ``${VAR}`` placeholders in provider sections are allowed: they
    become empty optional values. The enabled provider is then reported as
    misconfigured by :meth:`ProviderSettings.configuration_problems` instead
    of breaking the whole module. Credentials are never logged.
    """
    env = os.environ if environ is None else environ
    resolved = _resolve_path(
        path,
        environ=env,
        env_var="SOUNDDL_PROVIDERS_CONFIG",
        default=_DEFAULT_PROVIDERS_CONFIG_PATH,
    )
    if resolved is None:
        return ProviderSettings()
    parser = _read_ini(resolved)
    missing_env: list[str] = []
    payload = _parse_into_payload(
        parser,
        _PROVIDER_MODELS,
        environ=env,
        strict_env=False,
        missing_env=missing_env,
    )
    try:
        return ProviderSettings.model_validate(payload)
    except ValidationError as exc:
        raise ConfigValidationError(
            "SoundDL provider configuration validation failed",
            details={"errors": _validation_errors(exc)},
        ) from exc
