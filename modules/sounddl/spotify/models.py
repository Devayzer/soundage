"""Normalized Spotify metadata models and tolerant raw API response models.

Raw models mirror only fields consumed by SoundDL and ignore everything else,
so Spotify can add fields without breaking parsing. Normalized models reuse
the existing generic ``TrackMetadata``/``ArtistCredit``/``ArtworkReference``
foundation models where they already fit.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from ..providers.models import (
    ArtistCredit,
    ArtworkReference,
    DomainModel,
    ProviderMetadata,
    TrackMetadata,
)


class _ApiModel(BaseModel):
    """Lenient raw Spotify response model (ignores newly added fields)."""

    model_config = ConfigDict(extra="ignore", frozen=True)


class SpotifyImage(_ApiModel):
    url: str
    height: int | None = None
    width: int | None = None


class SpotifyExternalUrls(_ApiModel):
    spotify: str | None = None


class SpotifyExternalIds(_ApiModel):
    isrc: str | None = None
    ean: str | None = None
    upc: str | None = None


class SpotifyArtistRef(_ApiModel):
    """Simplified artist embedded in tracks and albums."""

    id: str | None = None
    name: str
    external_urls: SpotifyExternalUrls = Field(default_factory=SpotifyExternalUrls)


class SpotifyAlbumRef(_ApiModel):
    """Simplified album embedded in a track."""

    id: str | None = None
    name: str
    album_type: str | None = None
    release_date: str | None = None
    release_date_precision: str | None = None
    artists: tuple[SpotifyArtistRef, ...] = ()
    images: tuple[SpotifyImage, ...] = ()
    external_urls: SpotifyExternalUrls = Field(default_factory=SpotifyExternalUrls)


class SpotifyTrackObject(_ApiModel):
    """A full or simplified Spotify track object."""

    id: str
    name: str
    artists: tuple[SpotifyArtistRef, ...] = ()
    album: SpotifyAlbumRef | None = None
    duration_ms: int | None = Field(default=None, ge=0)
    track_number: int | None = None
    disc_number: int | None = None
    explicit: bool | None = None
    external_ids: SpotifyExternalIds | None = None
    external_urls: SpotifyExternalUrls = Field(default_factory=SpotifyExternalUrls)
    is_local: bool = False
    type: str | None = None


class SpotifyArtistObject(_ApiModel):
    """Get Artist response model.

    ``genres`` is optional because the current Spotify Web API may omit it.
    """

    id: str
    name: str
    images: tuple[SpotifyImage, ...] = ()
    genres: tuple[str, ...] = ()
    external_urls: SpotifyExternalUrls = Field(default_factory=SpotifyExternalUrls)


class SpotifyAlbumObject(_ApiModel):
    id: str
    name: str
    album_type: str | None = None
    total_tracks: int = Field(default=0, ge=0)
    release_date: str | None = None
    release_date_precision: str | None = None
    artists: tuple[SpotifyArtistRef, ...] = ()
    images: tuple[SpotifyImage, ...] = ()
    external_urls: SpotifyExternalUrls = Field(default_factory=SpotifyExternalUrls)
    external_ids: SpotifyExternalIds | None = None


class SpotifyPlaylistOwnerObject(_ApiModel):
    id: str | None = None
    display_name: str | None = None
    external_urls: SpotifyExternalUrls = Field(default_factory=SpotifyExternalUrls)


class SpotifyPlaylistItemsSummary(_ApiModel):
    total: int = Field(default=0, ge=0)


class SpotifyPlaylistObject(_ApiModel):
    id: str
    name: str
    description: str | None = None
    owner: SpotifyPlaylistOwnerObject | None = None
    images: tuple[SpotifyImage, ...] = ()
    snapshot_id: str | None = None
    public: bool | None = None
    external_urls: SpotifyExternalUrls = Field(default_factory=SpotifyExternalUrls)
    items: SpotifyPlaylistItemsSummary | None = None
    tracks: SpotifyPlaylistItemsSummary | None = None


class SpotifyPlaylistItemObject(_ApiModel):
    """One entry of ``GET /playlists/{id}/items``.

    Spotify currently names the payload ``item``. The deprecated ``track``
    field is accepted only as a fallback for older cached/mock responses.
    """

    added_at: str | None = None
    is_local: bool = False
    item: dict[str, object] | None = None
    track: dict[str, object] | None = None


class _SpotifyPagingBase(_ApiModel):
    href: str | None = None
    limit: int = Field(default=0, ge=0)
    next: str | None = None
    offset: int = Field(default=0, ge=0)
    previous: str | None = None
    total: int = Field(default=0, ge=0)


class SpotifyTrackPage(_SpotifyPagingBase):
    items: tuple[SpotifyTrackObject, ...] = ()


class SpotifyAlbumPage(_SpotifyPagingBase):
    items: tuple[SpotifyAlbumObject, ...] = ()


class SpotifyArtistPage(_SpotifyPagingBase):
    items: tuple[SpotifyArtistObject, ...] = ()


class SpotifyPlaylistPage(_SpotifyPagingBase):
    items: tuple[SpotifyPlaylistObject, ...] = ()


class SpotifyPlaylistItemPage(_SpotifyPagingBase):
    items: tuple[SpotifyPlaylistItemObject, ...] = ()


class SpotifySearchResponse(_ApiModel):
    tracks: SpotifyTrackPage | None = None
    albums: SpotifyAlbumPage | None = None
    artists: SpotifyArtistPage | None = None
    playlists: SpotifyPlaylistPage | None = None


# Normalized domain models -------------------------------------------------


class SpotifySearchType(StrEnum):
    TRACK = "track"
    ALBUM = "album"
    ARTIST = "artist"
    PLAYLIST = "playlist"


class SpotifyTrack(TrackMetadata):
    """Existing ``TrackMetadata`` specialized for Spotify's ID naming."""

    source: Literal["spotify"] = "spotify"

    @property
    def spotify_id(self) -> str:
        return self.source_track_id


class SpotifyArtist(DomainModel):
    spotify_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    images: tuple[ArtworkReference, ...] = ()
    genres: tuple[str, ...] = ()
    external_url: str | None = None


class SpotifyAlbum(DomainModel):
    spotify_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    artists: tuple[ArtistCredit, ...] = ()
    release_date: str | None = None
    total_tracks: int = Field(default=0, ge=0)
    artwork: tuple[ArtworkReference, ...] = ()
    tracks: tuple[SpotifyTrack, ...] = ()
    album_type: str | None = None
    external_url: str | None = None


class SpotifyPlaylistOwner(DomainModel):
    spotify_id: str | None = None
    display_name: str | None = None
    external_url: str | None = None


class SpotifyPlaylistSkippedItemReason(StrEnum):
    UNAVAILABLE = "unavailable"
    LOCAL = "local"
    NON_TRACK = "non_track"
    MALFORMED = "malformed"


class SpotifyPlaylistSkippedItem(DomainModel):
    position: int = Field(ge=0)
    reason: SpotifyPlaylistSkippedItemReason


class SpotifyPlaylist(DomainModel):
    spotify_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    description: str | None = None
    owner: SpotifyPlaylistOwner | None = None
    total_tracks: int = Field(default=0, ge=0)
    artwork: tuple[ArtworkReference, ...] = ()
    tracks: tuple[SpotifyTrack, ...] = ()
    snapshot_id: str | None = None
    external_url: str | None = None
    skipped_items: tuple[SpotifyPlaylistSkippedItem, ...] = ()


class SpotifySearchResults(DomainModel):
    query: str = Field(min_length=1, max_length=250)
    types: tuple[SpotifySearchType, ...] = ()
    tracks: tuple[SpotifyTrack, ...] = ()
    albums: tuple[SpotifyAlbum, ...] = ()
    artists: tuple[SpotifyArtist, ...] = ()
    playlists: tuple[SpotifyPlaylist, ...] = ()


class SpotifyAuthorizationRequest(DomainModel):
    """Browser URL for PKCE authorization. Never contains the verifier."""

    authorization_url: str
    state: str
    code_challenge: str
    code_challenge_method: Literal["S256"] = "S256"
    scopes: tuple[str, ...] = ()
    expires_at: datetime


class SpotifyAuthorizationResult(DomainModel):
    """Non-secret result of completing the PKCE callback."""

    account_key: str
    scopes: tuple[str, ...] = ()
    expires_at: datetime


class SpotifyProviderMetadata(ProviderMetadata):
    """Rich result for the generic ``MetadataProvider.fetch`` contract."""

    album: SpotifyAlbum | None = None
    artist: SpotifyArtist | None = None
    playlist: SpotifyPlaylist | None = None


__all__ = [
    "SpotifyAlbum",
    "SpotifyAlbumObject",
    "SpotifyAlbumPage",
    "SpotifyAlbumRef",
    "SpotifyArtist",
    "SpotifyArtistObject",
    "SpotifyArtistPage",
    "SpotifyArtistRef",
    "SpotifyAuthorizationRequest",
    "SpotifyAuthorizationResult",
    "SpotifyExternalIds",
    "SpotifyExternalUrls",
    "SpotifyImage",
    "SpotifyPlaylist",
    "SpotifyPlaylistItemObject",
    "SpotifyPlaylistItemPage",
    "SpotifyPlaylistItemsSummary",
    "SpotifyPlaylistObject",
    "SpotifyPlaylistOwner",
    "SpotifyPlaylistOwnerObject",
    "SpotifyPlaylistPage",
    "SpotifyPlaylistSkippedItem",
    "SpotifyPlaylistSkippedItemReason",
    "SpotifyProviderMetadata",
    "SpotifySearchResponse",
    "SpotifySearchResults",
    "SpotifySearchType",
    "SpotifyTrack",
    "SpotifyTrackObject",
    "SpotifyTrackPage",
]
