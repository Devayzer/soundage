"""Provider-specific settings, kept separate from general SoundDL settings."""

from __future__ import annotations

import re
from typing import Self
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator

from .settings import SoundDLConfigModel

_MARKET_RE = re.compile(r"^[A-Z]{2}$")
_HOST_RE = re.compile(r"^[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?$")


def _blank_to_none(value: object) -> object:
    if value is None:
        return None
    if isinstance(value, str) and not value.strip():
        return None
    return value


def _csv_items(value: object) -> object:
    if isinstance(value, str):
        return [part.strip() for part in value.split(",") if part.strip()]
    return value


def _require_https_url(value: str) -> str:
    parts = urlsplit(value)
    if parts.scheme != "https" or not parts.netloc:
        raise ValueError("must be an absolute https URL")
    return value.rstrip("/")


class SpotifyProviderSettings(SoundDLConfigModel):
    enabled: bool = True
    client_id: str | None = Field(default=None, max_length=512)
    client_secret: SecretStr | None = None
    user_authentication: bool = False
    redirect_uri: str | None = None
    scopes: tuple[str, ...] = ("playlist-read-private",)
    market: str | None = None
    api_base_url: str = "https://api.spotify.com/v1"
    accounts_base_url: str = "https://accounts.spotify.com"
    connect_timeout_seconds: int = Field(default=10, ge=1, le=120)
    read_timeout_seconds: int = Field(default=20, ge=1, le=600)
    max_rate_limit_retries: int = Field(default=3, ge=0, le=10)
    cache_ttl_seconds: int = Field(default=300, ge=0, le=86400)
    cache_max_entries: int = Field(default=2048, ge=1, le=100000)
    max_concurrent_requests: int = Field(default=4, ge=1, le=16)

    @field_validator("client_id", "client_secret", "redirect_uri", "market", mode="before")
    @classmethod
    def _optional_strings(cls, value: object) -> object:
        return _blank_to_none(value)

    @field_validator("scopes", mode="before")
    @classmethod
    def _scopes_from_csv(cls, value: object) -> object:
        return _csv_items(value)

    @field_validator("scopes")
    @classmethod
    def _validate_scopes(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        cleaned = tuple(dict.fromkeys(scope.strip() for scope in value if scope.strip()))
        return cleaned

    @field_validator("redirect_uri")
    @classmethod
    def _validate_redirect_uri(cls, value: str | None) -> str | None:
        if value is None:
            return None
        parts = urlsplit(value)
        if parts.scheme not in {"http", "https"} or not parts.netloc:
            raise ValueError("spotify.redirect_uri must be an absolute http(s) URL")
        return value

    @field_validator("market")
    @classmethod
    def _validate_market(cls, value: str | None) -> str | None:
        if value is None:
            return None
        market = value.upper()
        if not _MARKET_RE.match(market):
            raise ValueError("spotify.market must be a two-letter ISO country code")
        return market

    @field_validator("api_base_url", "accounts_base_url")
    @classmethod
    def _validate_api_urls(cls, value: str) -> str:
        return _require_https_url(value)

    @property
    def missing_required_credentials(self) -> tuple[str, ...]:
        if not self.enabled:
            return ()
        missing: list[str] = []
        if not self.client_id:
            missing.append("client_id")
        if self.client_secret is None or not self.client_secret.get_secret_value():
            missing.append("client_secret")
        if self.user_authentication and not self.redirect_uri:
            missing.append("redirect_uri")
        return tuple(missing)


class DirectProviderSettings(SoundDLConfigModel):
    enabled: bool = True
    allow_http: bool = False
    allowed_hosts: tuple[str, ...] = ()
    allow_private_networks: bool = False

    @field_validator("allowed_hosts", mode="before")
    @classmethod
    def _hosts_from_csv(cls, value: object) -> object:
        return _csv_items(value)

    @field_validator("allowed_hosts")
    @classmethod
    def _validate_hosts(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        hosts: list[str] = []
        for item in value:
            host = item.strip().casefold().rstrip(".")
            if (
                not host
                or len(host) > 253
                or ".." in host
                or not _HOST_RE.match(host)
            ):
                raise ValueError(f"invalid allowed host: {item!r}")
            if host not in hosts:
                hosts.append(host)
        return tuple(hosts)


class YouTubeProviderSettings(SoundDLConfigModel):
    enabled: bool = False
    api_key: SecretStr | None = None
    region_code: str = "US"
    relevance_language: str = "en"
    max_results: int = Field(default=10, ge=1, le=50)

    @field_validator("api_key", mode="before")
    @classmethod
    def _api_key_blank_to_none(cls, value: object) -> object:
        return _blank_to_none(value)

    @field_validator("region_code")
    @classmethod
    def _validate_region_code(cls, value: str) -> str:
        region = value.upper()
        if not _MARKET_RE.match(region):
            raise ValueError("youtube.region_code must be a two-letter country code")
        return region

    @field_validator("relevance_language")
    @classmethod
    def _validate_language(cls, value: str) -> str:
        if not re.match(r"^[a-z]{2,3}(?:-[A-Za-z0-9]+)?$", value):
            raise ValueError("youtube.relevance_language must be a language code")
        return value

    @property
    def missing_required_credentials(self) -> tuple[str, ...]:
        if not self.enabled:
            return ()
        if self.api_key is None or not self.api_key.get_secret_value():
            return ("api_key",)
        return ()


class SoundCloudProviderSettings(SoundDLConfigModel):
    enabled: bool = False
    client_id: str | None = Field(default=None, max_length=512)
    client_secret: SecretStr | None = None
    search_only: bool = True

    @field_validator("client_id", "client_secret", mode="before")
    @classmethod
    def _optional_strings(cls, value: object) -> object:
        return _blank_to_none(value)

    @field_validator("search_only")
    @classmethod
    def _must_be_search_only(cls, value: bool) -> bool:
        if not value:
            raise ValueError("soundcloud.search_only must remain true")
        return value

    @property
    def missing_required_credentials(self) -> tuple[str, ...]:
        if not self.enabled:
            return ()
        missing: list[str] = []
        if not self.client_id:
            missing.append("client_id")
        if self.client_secret is None or not self.client_secret.get_secret_value():
            missing.append("client_secret")
        return tuple(missing)


class ProviderSettings(SoundDLConfigModel):
    """Provider sections from ``config/sounddl.providers.ini``."""

    spotify: SpotifyProviderSettings = Field(default_factory=SpotifyProviderSettings)
    direct: DirectProviderSettings = Field(default_factory=DirectProviderSettings)
    youtube: YouTubeProviderSettings = Field(default_factory=YouTubeProviderSettings)
    soundcloud: SoundCloudProviderSettings = Field(
        default_factory=SoundCloudProviderSettings
    )

    def enabled_provider_ids(self) -> tuple[str, ...]:
        sections: dict[str, bool] = {
            "spotify": self.spotify.enabled,
            "direct": self.direct.enabled,
            "youtube": self.youtube.enabled,
            "soundcloud": self.soundcloud.enabled,
        }
        return tuple(name for name, enabled in sections.items() if enabled)

    def configuration_problems(self) -> dict[str, tuple[str, ...]]:
        """Return enabled providers that still miss required configuration."""
        problems: dict[str, tuple[str, ...]] = {}
        providers: dict[str, tuple[str, ...]] = {
            "spotify": self.spotify.missing_required_credentials,
            "youtube": self.youtube.missing_required_credentials,
            "soundcloud": self.soundcloud.missing_required_credentials,
        }
        for name, missing in providers.items():
            if missing:
                problems[name] = missing
        return problems
