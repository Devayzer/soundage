"""Typed, validated general settings for SoundDL.

Defaults and ranges correspond to §17.1 of SOUNDDL_ARCHITECTURE.md. These
models do not perform IO; loading an INI file is handled by
:mod:`modules.sounddl.config.loader`.
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import PurePosixPath, PureWindowsPath
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class SoundDLConfigModel(BaseModel):
    """Common strict model settings for SoundDL configuration."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        allow_inf_nan=False,
        str_strip_whitespace=True,
        populate_by_name=True,
    )


class AudioFormat(StrEnum):
    MP3 = "mp3"
    FLAC = "flac"
    M4A = "m4a"
    OGG = "ogg"
    OPUS = "opus"
    WAV = "wav"


class MainSettings(SoundDLConfigModel):
    enabled: bool = True
    auto_import: bool = True
    audio_only: bool = True

    @field_validator("audio_only")
    @classmethod
    def _must_be_audio_only(cls, value: bool) -> bool:
        if not value:
            raise ValueError("audio_only=false is not supported in v1")
        return value


class SearchSettings(SoundDLConfigModel):
    enabled: bool = True
    parallel_search: bool = True
    default_limit: int = Field(default=20, ge=1, le=50)
    cache_ttl: int = Field(default=300, ge=0, le=86400)
    timeout: int = Field(default=15, ge=1, le=120)
    max_concurrent: int = Field(default=2, ge=1, le=10)
    max_tracks_per_batch: int = Field(default=500, ge=1, le=5000)


class QueueSettings(SoundDLConfigModel):
    max_concurrent: int = Field(default=10, ge=1, le=10)
    priority_enabled: bool = True
    persist_queue: bool = True
    retry_attempts: int = Field(default=3, ge=0, le=10)
    retry_delay: int = Field(default=5, ge=0, le=3600)
    retry_backoff: float = Field(default=2.0, ge=1.0, le=10.0)
    retry_max_delay: int = Field(default=300, ge=0, le=86400)
    lease_ttl_seconds: int = Field(default=45, ge=15, le=600)
    heartbeat_interval_seconds: int = Field(default=10, ge=1, le=300)

    @model_validator(mode="after")
    def _validate_heartbeat(self) -> Self:
        if self.heartbeat_interval_seconds * 2 >= self.lease_ttl_seconds:
            raise ValueError(
                "heartbeat_interval_seconds must be less than half of lease_ttl_seconds"
            )
        return self


class DownloadSettings(SoundDLConfigModel):
    quality: str = "original"
    resume: bool = True
    http_range: bool = True
    verify_ssl: bool = True
    connect_timeout: int = Field(default=15, ge=1, le=120)
    read_timeout: int = Field(default=60, ge=1, le=600)
    max_file_size_mb: int = Field(default=500, ge=1, le=10240)
    max_redirects: int = Field(default=5, ge=0, le=10)
    chunk_size_kb: int = Field(default=256, ge=8, le=4096)
    progress_emit_interval_ms: int = Field(default=1000, ge=250, le=10000)

    @field_validator("quality")
    @classmethod
    def _only_original_quality(cls, value: str) -> str:
        if value != "original":
            raise ValueError("download.quality only supports 'original' in v1")
        return value


class AudioSettings(SoundDLConfigModel):
    # ``validate`` is a deprecated BaseModel attribute, so the INI key is
    # exposed as an alias while the Python attribute has a descriptive name.
    validation_enabled: bool = Field(default=True, alias="validate")
    preserve_original: bool = True
    transcode: bool = False
    normalize: bool = False
    detect_corruption: bool = True
    allowed_formats: frozenset[AudioFormat] = Field(
        default_factory=lambda: frozenset(AudioFormat),
    )
    ffprobe_path: str = Field(default="ffprobe", min_length=1)
    ffmpeg_path: str = Field(default="ffmpeg", min_length=1)
    probe_timeout_seconds: int = Field(default=30, ge=1, le=300)
    decode_timeout_seconds: int = Field(default=600, ge=1, le=3600)
    duration_delta_hard_fail_ms: int = Field(default=15000, ge=0, le=120000)

    @field_validator("allowed_formats", mode="before")
    @classmethod
    def _split_allowed_formats(cls, value: object) -> object:
        if isinstance(value, str):
            return [part.strip().casefold() for part in value.split(",") if part.strip()]
        return value

    @field_validator("allowed_formats")
    @classmethod
    def _non_empty_allowed_formats(
        cls, value: frozenset[AudioFormat]
    ) -> frozenset[AudioFormat]:
        if not value:
            raise ValueError("audio.allowed_formats must not be empty")
        return value

    @field_validator("preserve_original")
    @classmethod
    def _preserve_original(cls, value: bool) -> bool:
        if not value:
            raise ValueError("audio.preserve_original must be true in v1")
        return value

    @field_validator("transcode")
    @classmethod
    def _no_transcoding(cls, value: bool) -> bool:
        if value:
            raise ValueError("audio.transcode=true is not supported in v1")
        return value

    @field_validator("normalize")
    @classmethod
    def _no_normalization(cls, value: bool) -> bool:
        if value:
            raise ValueError("audio.normalize=true is not supported in v1")
        return value


class MetadataSettings(SoundDLConfigModel):
    enabled: bool = True
    write_tags: bool = True
    artwork: bool = True
    preserve_existing: bool = True
    preferred_artwork_size: int = Field(default=640, ge=64, le=3000)
    max_artwork_bytes: int = Field(default=10485760, ge=1024, le=52428800)


class StorageSettings(SoundDLConfigModel):
    temporary_dir: str = Field(default="/data/sounddl/temp", min_length=1)
    cleanup_on_success: bool = True
    cleanup_on_cancel: bool = True
    cleanup_on_failure: bool = False
    orphan_grace_hours: int = Field(default=24, ge=1, le=720)
    min_free_space_mb: int = Field(default=256, ge=0, le=102400)

    @field_validator("temporary_dir")
    @classmethod
    def _temporary_dir_must_be_absolute(cls, value: str) -> str:
        posix_absolute = PurePosixPath(value).is_absolute()
        windows_absolute = PureWindowsPath(value).is_absolute()
        if "\x00" in value or not (posix_absolute or windows_absolute):
            raise ValueError("storage.temporary_dir must be an absolute path")
        return value


class LibrarySettings(SoundDLConfigModel):
    auto_import: bool = True
    skip_duplicates: bool = True
    hash_algorithm: str = "sha256"

    @field_validator("hash_algorithm")
    @classmethod
    def _only_sha256(cls, value: str) -> str:
        if value != "sha256":
            raise ValueError("library.hash_algorithm only supports 'sha256' in v1")
        return value


class MatchingSettings(SoundDLConfigModel):
    weight_isrc: int = Field(default=40, ge=0, le=100)
    weight_title: int = Field(default=20, ge=0, le=100)
    weight_artist: int = Field(default=20, ge=0, le=100)
    weight_duration: int = Field(default=15, ge=0, le=100)
    weight_album: int = Field(default=5, ge=0, le=100)
    auto_select_score: float = Field(default=0.92, ge=0.0, le=1.0)
    auto_select_coverage: float = Field(default=0.60, ge=0.0, le=1.0)
    auto_select_margin: float = Field(default=0.08, ge=0.0, le=1.0)
    review_score: float = Field(default=0.65, ge=0.0, le=1.0)
    weak_score: float = Field(default=0.45, ge=0.0, le=1.0)
    duration_free_ms: int = Field(default=1500, ge=0, le=60000)
    duration_tolerance_ms: int = Field(default=10000, ge=0, le=600000)
    remaster_penalty: float = Field(default=0.03, ge=0.0, le=0.5)
    version_conflict_cap: float = Field(default=0.49, ge=0.0, le=1.0)
    min_track_duration_ms: int = Field(default=30000, ge=0, le=600000)
    suspicious_duration_delta_ms: int = Field(default=15000, ge=0, le=600000)

    @model_validator(mode="after")
    def _validate_weights_and_thresholds(self) -> Self:
        total_weight = (
            self.weight_isrc
            + self.weight_title
            + self.weight_artist
            + self.weight_duration
            + self.weight_album
        )
        if total_weight <= 0:
            raise ValueError("matching weights must have a positive sum")
        if not (self.weak_score <= self.review_score <= self.auto_select_score):
            raise ValueError(
                "matching thresholds must satisfy "
                "weak_score <= review_score <= auto_select_score"
            )
        if self.duration_tolerance_ms < self.duration_free_ms:
            raise ValueError(
                "matching.duration_tolerance_ms must be >= matching.duration_free_ms"
            )
        return self


class WebSocketSettings(SoundDLConfigModel):
    enabled: bool = True
    poll_interval_ms: int = Field(default=250, ge=50, le=5000)
    replay_limit: int = Field(default=500, ge=0, le=5000)
    retention_hours: int = Field(default=24, ge=1, le=720)
    heartbeat_seconds: int = Field(default=30, ge=10, le=120)


class SoundDLSettings(SoundDLConfigModel):
    """All settings from ``config/sounddl.ini`` grouped by section."""

    main: MainSettings = Field(default_factory=MainSettings)
    search: SearchSettings = Field(default_factory=SearchSettings)
    queue: QueueSettings = Field(default_factory=QueueSettings)
    download: DownloadSettings = Field(default_factory=DownloadSettings)
    audio: AudioSettings = Field(default_factory=AudioSettings)
    metadata: MetadataSettings = Field(default_factory=MetadataSettings)
    storage: StorageSettings = Field(default_factory=StorageSettings)
    library: LibrarySettings = Field(default_factory=LibrarySettings)
    matching: MatchingSettings = Field(default_factory=MatchingSettings)
    websocket: WebSocketSettings = Field(default_factory=WebSocketSettings)

    @property
    def effective_auto_import(self) -> bool:
        """Auto-import is active only when both documented switches are true."""
        return self.main.auto_import and self.library.auto_import
