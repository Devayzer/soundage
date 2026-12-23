"""Map raw Spotify API responses to SoundDL metadata models."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal, cast

from pydantic import ValidationError

from ..providers.models import AlbumReference, ArtistCredit, ArtworkReference
from .errors import SpotifyInvalidResponseError
from .models import (
    SpotifyAlbum,
    SpotifyAlbumObject,
    SpotifyAlbumRef,
    SpotifyArtist,
    SpotifyArtistObject,
    SpotifyArtistRef,
    SpotifyImage,
    SpotifyPlaylist,
    SpotifyPlaylistItemObject,
    SpotifyPlaylistObject,
    SpotifyPlaylistOwner,
    SpotifyPlaylistSkippedItem,
    SpotifyPlaylistSkippedItemReason,
    SpotifySearchResponse,
    SpotifySearchResults,
    SpotifySearchType,
    SpotifyTrack,
    SpotifyTrackObject,
)

_ALBUM_TYPES = frozenset({"album", "single", "compilation"})
_AlbumType = Literal["album", "single", "compilation"]


def _invalid_field_details(exc: ValidationError) -> list[dict[str, str]]:
    return [
        {
            "loc": ".".join(str(part) for part in item.get("loc", ())),
            "type": str(item.get("type", "value_error")),
        }
        for item in exc.errors()
    ]


def _invalid_metadata(label: str, exc: ValidationError) -> SpotifyInvalidResponseError:
    return SpotifyInvalidResponseError(
        f"Spotify returned incomplete {label} metadata",
        details={"endpoint": label, "errors": _invalid_field_details(exc)},
    )


class SpotifyMetadataNormalizer:
    """Pure normalization; performs no network or storage IO."""

    def normalize_track(self, raw: SpotifyTrackObject) -> SpotifyTrack:
        return self._build_track(raw, raw.album, album_context=None)

    def normalize_album_track(
        self,
        raw: SpotifyTrackObject,
        album: SpotifyAlbumObject,
    ) -> SpotifyTrack:
        return self._build_track(raw, raw.album, album_context=album)

    def normalize_album(
        self,
        raw: SpotifyAlbumObject,
        track_objects: Sequence[SpotifyTrackObject] = (),
    ) -> SpotifyAlbum:
        try:
            return SpotifyAlbum(
                spotify_id=raw.id,
                name=raw.name,
                artists=self._artists(raw.artists),
                release_date=raw.release_date,
                total_tracks=raw.total_tracks,
                artwork=self._artwork(raw.images),
                tracks=tuple(self.normalize_album_track(track, raw) for track in track_objects),
                album_type=self._album_type(raw.album_type),
                external_url=raw.external_urls.spotify,
            )
        except ValidationError as exc:
            raise _invalid_metadata("album", exc) from exc

    def normalize_artist(self, raw: SpotifyArtistObject) -> SpotifyArtist:
        try:
            return SpotifyArtist(
                spotify_id=raw.id,
                name=raw.name,
                images=self._artwork(raw.images),
                genres=tuple(genre.strip() for genre in raw.genres if genre.strip()),
                external_url=raw.external_urls.spotify,
            )
        except ValidationError as exc:
            raise _invalid_metadata("artist", exc) from exc

    def normalize_playlist(
        self,
        raw: SpotifyPlaylistObject,
        items: Sequence[SpotifyPlaylistItemObject],
        *,
        total_tracks: int | None = None,
    ) -> SpotifyPlaylist:
        tracks: list[SpotifyTrack] = []
        skipped: list[SpotifyPlaylistSkippedItem] = []
        for position, entry in enumerate(items):
            payload = entry.item if entry.item is not None else entry.track
            payload_is_local = bool(payload.get("is_local")) if isinstance(payload, dict) else False
            if entry.is_local or payload_is_local:
                skipped.append(
                    SpotifyPlaylistSkippedItem(
                        position=position,
                        reason=SpotifyPlaylistSkippedItemReason.LOCAL,
                    )
                )
                continue
            if payload is None:
                skipped.append(
                    SpotifyPlaylistSkippedItem(
                        position=position,
                        reason=SpotifyPlaylistSkippedItemReason.UNAVAILABLE,
                    )
                )
                continue
            if payload.get("type") != "track":
                skipped.append(
                    SpotifyPlaylistSkippedItem(
                        position=position,
                        reason=SpotifyPlaylistSkippedItemReason.NON_TRACK,
                    )
                )
                continue
            try:
                track_obj = SpotifyTrackObject.model_validate(payload)
                tracks.append(self.normalize_track(track_obj))
            except (ValidationError, SpotifyInvalidResponseError):
                skipped.append(
                    SpotifyPlaylistSkippedItem(
                        position=position,
                        reason=SpotifyPlaylistSkippedItemReason.MALFORMED,
                    )
                )
        resolved_total = total_tracks
        if resolved_total is None:
            if raw.items is not None:
                resolved_total = raw.items.total
            elif raw.tracks is not None:
                resolved_total = raw.tracks.total
            else:
                resolved_total = len(items)
        owner = None
        if raw.owner is not None:
            owner = SpotifyPlaylistOwner(
                spotify_id=raw.owner.id,
                display_name=raw.owner.display_name,
                external_url=raw.owner.external_urls.spotify,
            )
        try:
            return SpotifyPlaylist(
                spotify_id=raw.id,
                name=raw.name,
                description=raw.description,
                owner=owner,
                total_tracks=resolved_total,
                artwork=self._artwork(raw.images),
                tracks=tuple(tracks),
                snapshot_id=raw.snapshot_id,
                external_url=raw.external_urls.spotify,
                skipped_items=tuple(skipped),
            )
        except ValidationError as exc:
            raise _invalid_metadata("playlist", exc) from exc

    def normalize_search(
        self,
        raw: SpotifySearchResponse,
        *,
        query: str,
        types: Sequence[SpotifySearchType],
    ) -> SpotifySearchResults:
        try:
            tracks = (
                tuple(self.normalize_track(item) for item in raw.tracks.items)
                if raw.tracks is not None
                else ()
            )
            albums = (
                tuple(self.normalize_album(item) for item in raw.albums.items)
                if raw.albums is not None
                else ()
            )
            artists = (
                tuple(self.normalize_artist(item) for item in raw.artists.items)
                if raw.artists is not None
                else ()
            )
            playlists = (
                tuple(self.normalize_playlist(item, ()) for item in raw.playlists.items)
                if raw.playlists is not None
                else ()
            )
            return SpotifySearchResults(
                query=query.strip(),
                types=tuple(types),
                tracks=tracks,
                albums=albums,
                artists=artists,
                playlists=playlists,
            )
        except ValidationError as exc:
            raise _invalid_metadata("search results", exc) from exc

    def _build_track(
        self,
        raw: SpotifyTrackObject,
        album_ref: SpotifyAlbumRef | None,
        *,
        album_context: SpotifyAlbumObject | None,
    ) -> SpotifyTrack:
        album_reference: AlbumReference | None = None
        artwork: tuple[ArtworkReference, ...] = ()
        release_date: str | None = None
        if album_ref is not None:
            album_name = album_ref.name.strip()
            if album_name:
                release_date = album_ref.release_date
                artwork = self._artwork(album_ref.images)
                album_reference = AlbumReference(
                    id=album_ref.id,
                    name=album_name,
                    album_type=self._album_type(album_ref.album_type),
                    release_date=release_date,
                )
        elif album_context is not None:
            album_name = album_context.name.strip()
            if album_name:
                release_date = album_context.release_date
                artwork = self._artwork(album_context.images)
                album_reference = AlbumReference(
                    id=album_context.id,
                    name=album_name,
                    album_type=self._album_type(album_context.album_type),
                    release_date=release_date,
                )
        isrc: str | None = None
        if raw.external_ids is not None and raw.external_ids.isrc:
            normalized_isrc = raw.external_ids.isrc.replace("-", "").replace(" ", "").upper()
            isrc = normalized_isrc or None
        try:
            return SpotifyTrack(
                source_track_id=raw.id,
                title=raw.name,
                artists=self._artists(raw.artists),
                album=album_reference,
                duration_ms=raw.duration_ms,
                isrc=isrc,
                disc_number=raw.disc_number,
                track_number=raw.track_number,
                release_date=release_date,
                artwork=artwork,
                explicit=raw.explicit,
                external_url=raw.external_urls.spotify,
            )
        except ValidationError as exc:
            raise _invalid_metadata("track", exc) from exc

    @staticmethod
    def _artists(artists: Sequence[SpotifyArtistRef]) -> tuple[ArtistCredit, ...]:
        return tuple(
            ArtistCredit(id=artist.id, name=artist.name)
            for artist in artists
            if artist.name.strip()
        )

    @staticmethod
    def _artwork(images: Sequence[SpotifyImage]) -> tuple[ArtworkReference, ...]:
        return tuple(
            ArtworkReference(url=image.url, width=image.width, height=image.height)
            for image in images
            if image.url.strip()
        )

    @staticmethod
    def _album_type(value: str | None) -> _AlbumType | None:
        if value is None:
            return None
        normalized = value.strip().casefold()
        return cast(_AlbumType, normalized) if normalized in _ALBUM_TYPES else None
