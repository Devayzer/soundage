"""Domain DTOs for providers and metadata shared by capability contracts."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator


class DomainModel(BaseModel):
    """Strict, immutable data model used by provider-facing DTOs."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        allow_inf_nan=False,
        str_strip_whitespace=True,
    )


class Capability(StrEnum):
    SEARCH = "search"
    METADATA = "metadata"
    DOWNLOAD = "download"


class ProviderHealthStatus(StrEnum):
    UNKNOWN = "unknown"
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    RATE_LIMITED = "rate_limited"
    QUOTA_EXHAUSTED = "quota_exhausted"
    AUTH_REQUIRED = "auth_required"
    MISCONFIGURED = "misconfigured"
    DISABLED = "disabled"


class Availability(StrEnum):
    AVAILABLE = "available"
    AUTH_REQUIRED = "auth_required"
    UNAVAILABLE = "unavailable"
    PREVIEW_ONLY = "preview_only"
    UNKNOWN = "unknown"


class ProviderDescriptor(DomainModel):
    """Immutable identity and declared capabilities of a provider."""

    id: str = Field(pattern=r"^[a-z][a-z0-9_-]{0,31}$")
    display_name: str = Field(min_length=1, max_length=100)
    capabilities: frozenset[Capability]
    config_section: str = Field(pattern=r"^[a-z][a-z0-9_-]{0,63}$")
    requires_credentials: bool = False
    contract_version: str = Field(default="1.0", min_length=1, max_length=32)

    @field_validator("capabilities")
    @classmethod
    def _at_least_one_capability(cls, value: frozenset[Capability]) -> frozenset[Capability]:
        if not value:
            raise ValueError("a provider must declare at least one capability")
        return value


class ProviderHealth(DomainModel):
    provider_id: str = Field(min_length=1, max_length=32)
    status: ProviderHealthStatus = ProviderHealthStatus.UNKNOWN
    reason: str | None = Field(default=None, max_length=255)
    cooldown_until: datetime | None = None
    last_checked_at: datetime | None = None
    last_success_at: datetime | None = None


class ArtistCredit(DomainModel):
    name: str = Field(min_length=1, max_length=512)
    id: str | None = Field(default=None, max_length=255)


class AlbumReference(DomainModel):
    name: str = Field(min_length=1, max_length=512)
    id: str | None = Field(default=None, max_length=128)
    album_type: Literal["album", "single", "compilation"] | None = None
    release_date: str | None = Field(default=None, max_length=10)


class ArtworkReference(DomainModel):
    url: str = Field(min_length=1, max_length=2048)
    width: int | None = Field(default=None, ge=0)
    height: int | None = Field(default=None, ge=0)


class TrackMetadata(DomainModel):
    """Normalized metadata supplied by a metadata provider."""

    source: str = Field(min_length=1, max_length=32)
    source_track_id: str = Field(min_length=1, max_length=128)
    title: str = Field(min_length=1, max_length=512)
    artists: tuple[ArtistCredit, ...] = ()
    album: AlbumReference | None = None
    duration_ms: int | None = Field(default=None, ge=0)
    isrc: str | None = Field(default=None, max_length=16)
    disc_number: int | None = Field(default=None, ge=1)
    track_number: int | None = Field(default=None, ge=1)
    track_total: int | None = Field(default=None, ge=1)
    disc_total: int | None = Field(default=None, ge=1)
    release_date: str | None = Field(default=None, max_length=10)
    genre: tuple[str, ...] = ()
    artwork: tuple[ArtworkReference, ...] = ()
    explicit: bool | None = None
    version_hints: tuple[str, ...] = ()
    external_url: str | None = Field(default=None, max_length=2048)
    language: str | None = Field(default=None, max_length=32)


class SearchRequest(DomainModel):
    """Search criteria built from a normalized target track."""

    query: str | None = Field(default=None, min_length=1, max_length=512)
    title: str | None = Field(default=None, min_length=1, max_length=512)
    artists: tuple[str, ...] = ()
    album_name: str | None = Field(default=None, max_length=512)
    duration_ms: int | None = Field(default=None, ge=0)
    isrc: str | None = Field(default=None, max_length=16)
    version_hints: tuple[str, ...] = ()
    query_variants: tuple[str, ...] = ()
    limit: int = Field(default=20, ge=1, le=50)
    locale: str | None = None
    market: str | None = None

    @model_validator(mode="after")
    def _requires_some_query(self) -> Self:
        if not (self.query or self.title or self.query_variants):
            raise ValueError("search request needs query, title or query_variants")
        return self


class ProviderContext(DomainModel):
    """Non-secret execution context passed to provider adapters."""

    request_id: str | None = Field(default=None, max_length=128)
    credential_scope: str | None = Field(default=None, max_length=128)
    timeout_seconds: float | None = Field(default=None, gt=0)
    locale: str | None = None


class ProviderReference(DomainModel):
    kind: Literal["track", "album", "artist", "playlist"]
    external_id: str = Field(min_length=1, max_length=255)


class ProviderMetadata(DomainModel):
    provider_id: str = Field(min_length=1, max_length=32)
    reference: ProviderReference
    track: TrackMetadata | None = None
    tracks: tuple[TrackMetadata, ...] = ()
    warnings: tuple[str, ...] = ()


class ProviderCandidate(DomainModel):
    """A candidate returned by a SearchProvider before matching/ranking."""

    provider_id: str = Field(min_length=1, max_length=32)
    external_id: str = Field(min_length=1, max_length=255)
    title: str = Field(min_length=1, max_length=512)
    artists: tuple[ArtistCredit, ...] = ()
    album_name: str | None = Field(default=None, max_length=512)
    duration_ms: int | None = Field(default=None, ge=0)
    isrc: str | None = Field(default=None, max_length=16)
    version_tags: tuple[str, ...] = ()
    availability: Availability = Availability.UNKNOWN
    canonical_url: str | None = Field(default=None, max_length=2048)
    provider_rank: int | None = Field(default=None, ge=0)
    metadata: dict[str, object] = Field(default_factory=dict)


class SelectionSnapshot(DomainModel):
    """The provider candidate selected for download."""

    provider_id: str = Field(min_length=1, max_length=32)
    external_id: str = Field(min_length=1, max_length=255)
    title: str = Field(min_length=1, max_length=512)
    artists: tuple[ArtistCredit, ...] = ()
    album_name: str | None = Field(default=None, max_length=512)
    duration_ms: int | None = Field(default=None, ge=0)
    isrc: str | None = Field(default=None, max_length=16)
    version_tags: tuple[str, ...] = ()
    canonical_url: str | None = Field(default=None, max_length=2048)
    format_hint: str | None = Field(default=None, max_length=32)


class DownloadValidators(DomainModel):
    etag: str | None = Field(default=None, max_length=512)
    last_modified: str | None = Field(default=None, max_length=255)


class DownloadPlan(DomainModel):
    """A provider-prepared source description. URL and headers are secret."""

    provider_id: str = Field(min_length=1, max_length=32)
    url: SecretStr
    headers: tuple[tuple[str, SecretStr], ...] = ()
    expected_size_bytes: int | None = Field(default=None, ge=0)
    content_type: str | None = None
    range_supported: bool | None = None
    expires_at: datetime | None = None
