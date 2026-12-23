"""Spotify normalization tests for tracks, albums, artists, playlists and search."""

from __future__ import annotations

from typing import Any

import pytest

from modules.sounddl.providers.models import TrackMetadata
from modules.sounddl.spotify.errors import SpotifyInvalidResponseError
from modules.sounddl.spotify.models import (
    SpotifyAlbumObject,
    SpotifyArtistObject,
    SpotifyPlaylistItemObject,
    SpotifyPlaylistObject,
    SpotifyPlaylistSkippedItemReason,
    SpotifySearchResponse,
    SpotifySearchType,
    SpotifyTrackObject,
)
from modules.sounddl.spotify.normalizer import SpotifyMetadataNormalizer
from tests.sounddl.support.spotify import (
    ALBUM_ID,
    ALT_TRACK_IDS,
    ARTIST_ID,
    PLAYLIST_ID,
    TRACK_ID,
    album_object,
    artist_object,
    page,
    playlist_item,
    playlist_object,
    track_object,
)


def test_normalize_track_with_full_metadata() -> None:
    normalizer = SpotifyMetadataNormalizer()
    raw = SpotifyTrackObject.model_validate(track_object())

    track = normalizer.normalize_track(raw)

    assert isinstance(track, TrackMetadata)
    assert track.source == "spotify"
    assert track.source_track_id == TRACK_ID
    assert track.spotify_id == TRACK_ID
    assert track.title == "Test Track"
    assert track.artists[0].id == ARTIST_ID
    assert track.artists[0].name == "Test Artist"
    assert track.album is not None
    assert track.album.id == ALBUM_ID
    assert track.album.name == "Test Album"
    assert track.album.album_type == "album"
    assert track.release_date == "2024-05-01"
    assert track.duration_ms == 210000
    assert track.track_number == 1
    assert track.disc_number == 1
    assert track.isrc == "USABC1234567"
    assert track.artwork[0].width == 640
    assert track.artwork[0].url == "https://i.scdn.co/image/test-640"
    assert track.external_url == f"https://open.spotify.com/track/{TRACK_ID}"
    assert track.explicit is False


def test_normalize_track_allows_missing_optional_fields() -> None:
    normalizer = SpotifyMetadataNormalizer()
    raw = SpotifyTrackObject.model_validate({"id": TRACK_ID, "name": "Minimal Track"})

    track = normalizer.normalize_track(raw)

    assert track.title == "Minimal Track"
    assert track.artists == ()
    assert track.album is None
    assert track.duration_ms is None
    assert track.isrc is None
    assert track.artwork == ()
    assert track.track_number is None
    assert track.disc_number is None
    assert track.release_date is None
    assert track.external_url is None
    assert track.spotify_id == TRACK_ID


def test_normalize_track_normalizes_isrc() -> None:
    raw = SpotifyTrackObject.model_validate(
        {"id": TRACK_ID, "name": "Track", "external_ids": {"isrc": "us-abc-123-4567"}}
    )
    track = SpotifyMetadataNormalizer().normalize_track(raw)
    assert track.isrc == "USABC1234567"


def test_normalize_album_with_simplified_tracks_uses_album_context() -> None:
    normalizer = SpotifyMetadataNormalizer()
    raw_tracks = [
        SpotifyTrackObject.model_validate(
            track_object(ALT_TRACK_IDS[0], name="First", include_album=False, isrc=None)
        ),
        SpotifyTrackObject.model_validate(
            track_object(ALT_TRACK_IDS[1], name="Second", include_album=False, isrc=None)
        ),
    ]
    raw_album = SpotifyAlbumObject.model_validate(album_object(total_tracks=2))

    album = normalizer.normalize_album(raw_album, raw_tracks)

    assert album.spotify_id == ALBUM_ID
    assert album.name == "Test Album"
    assert album.total_tracks == 2
    assert album.release_date == "2024-05-01"
    assert album.artists[0].name == "Test Artist"
    assert album.artwork[0].url == "https://i.scdn.co/image/test-640"
    assert [track.title for track in album.tracks] == ["First", "Second"]
    assert all(track.isrc is None for track in album.tracks)
    assert all(track.album is not None for track in album.tracks)
    assert all(track.album is not None and track.album.id == ALBUM_ID for track in album.tracks)
    assert all(track.release_date == "2024-05-01" for track in album.tracks)
    assert all(track.artwork for track in album.tracks)


def test_normalize_artist_handles_missing_and_present_genres() -> None:
    normalizer = SpotifyMetadataNormalizer()
    with_genres = normalizer.normalize_artist(
        SpotifyArtistObject.model_validate(artist_object(genres=["art rock", "indie"]))
    )
    without_genres = normalizer.normalize_artist(
        SpotifyArtistObject.model_validate(artist_object(genres=None))
    )

    assert with_genres.spotify_id == ARTIST_ID
    assert with_genres.genres == ("art rock", "indie")
    assert with_genres.images[0].url == "https://i.scdn.co/image/test-artist"
    assert with_genres.external_url == f"https://open.spotify.com/artist/{ARTIST_ID}"
    assert without_genres.genres == ()


def test_normalize_playlist_skips_bad_entries_but_preserves_positions() -> None:
    normalizer = SpotifyMetadataNormalizer()
    entries = [
        playlist_item(track_object(TRACK_ID, name="Kept One")),
        playlist_item(None),
        playlist_item(
            {"id": "local-track-id", "name": "Local File", "type": "track", "is_local": True},
            is_local=True,
        ),
        playlist_item({"id": "episode-id", "name": "Podcast episode", "type": "episode"}),
        playlist_item({"type": "track", "id": ALT_TRACK_IDS[2]}),  # missing name
        playlist_item(track_object(ALT_TRACK_IDS[0], name="Kept Two"), legacy=True),
    ]
    raw_items = [SpotifyPlaylistItemObject.model_validate(entry) for entry in entries]
    raw_playlist = SpotifyPlaylistObject.model_validate(playlist_object(total_items=6))

    playlist = normalizer.normalize_playlist(raw_playlist, raw_items, total_tracks=6)

    assert playlist.spotify_id == PLAYLIST_ID
    assert playlist.name == "Test Playlist"
    assert playlist.description == "Synthetic playlist"
    assert playlist.owner is not None
    assert playlist.owner.spotify_id == "test-owner"
    assert playlist.owner.display_name == "Test Owner"
    assert playlist.total_tracks == 6
    assert playlist.snapshot_id == "snapshot-1"
    assert [track.title for track in playlist.tracks] == ["Kept One", "Kept Two"]
    assert [item.position for item in playlist.skipped_items] == [1, 2, 3, 4]
    assert [item.reason for item in playlist.skipped_items] == [
        SpotifyPlaylistSkippedItemReason.UNAVAILABLE,
        SpotifyPlaylistSkippedItemReason.LOCAL,
        SpotifyPlaylistSkippedItemReason.NON_TRACK,
        SpotifyPlaylistSkippedItemReason.MALFORMED,
    ]


def test_normalize_playlist_uses_raw_total_when_not_passed() -> None:
    normalizer = SpotifyMetadataNormalizer()
    raw_playlist = SpotifyPlaylistObject.model_validate(playlist_object(total_items=10))
    raw_items = [SpotifyPlaylistItemObject.model_validate(playlist_item(track_object()))]

    playlist = normalizer.normalize_playlist(raw_playlist, raw_items)

    assert playlist.total_tracks == 10
    assert len(playlist.tracks) == 1
    assert playlist.skipped_items == ()


def test_normalize_playlist_tolerates_missing_optional_metadata() -> None:
    normalizer = SpotifyMetadataNormalizer()
    raw_playlist = SpotifyPlaylistObject.model_validate({"id": PLAYLIST_ID, "name": "Bare"})
    playlist = normalizer.normalize_playlist(raw_playlist, [])

    assert playlist.name == "Bare"
    assert playlist.description is None
    assert playlist.owner is None
    assert playlist.artwork == ()
    assert playlist.tracks == ()
    assert playlist.total_tracks == 0
    assert playlist.snapshot_id is None


def test_normalize_search_returns_all_supported_categories() -> None:
    normalizer = SpotifyMetadataNormalizer()
    raw_payload: dict[str, Any] = {
        "tracks": page([track_object(TRACK_ID, name="Found Track")], total=1, limit=10),
        "albums": page([album_object(ALBUM_ID, name="Found Album")], total=1, limit=10),
        "artists": page([artist_object(ARTIST_ID, name="Found Artist")], total=1, limit=10),
        "playlists": page(
            [playlist_object(PLAYLIST_ID, name="Found Playlist", total_items=12)],
            total=1,
            limit=10,
        ),
    }
    raw = SpotifySearchResponse.model_validate(raw_payload)

    results = normalizer.normalize_search(
        raw,
        query="found",
        types=(
            SpotifySearchType.TRACK,
            SpotifySearchType.ALBUM,
            SpotifySearchType.ARTIST,
            SpotifySearchType.PLAYLIST,
        ),
    )

    assert results.query == "found"
    assert [item.title for item in results.tracks] == ["Found Track"]
    assert [item.name for item in results.albums] == ["Found Album"]
    assert [item.name for item in results.artists] == ["Found Artist"]
    assert [item.name for item in results.playlists] == ["Found Playlist"]
    assert results.playlists[0].total_tracks == 12
    assert results.types == (
        SpotifySearchType.TRACK,
        SpotifySearchType.ALBUM,
        SpotifySearchType.ARTIST,
        SpotifySearchType.PLAYLIST,
    )


def test_incomplete_required_metadata_raises_typed_error() -> None:
    normalizer = SpotifyMetadataNormalizer()
    with pytest.raises(SpotifyInvalidResponseError):
        normalizer.normalize_track(
            SpotifyTrackObject.model_validate({"id": TRACK_ID, "name": "   "})
        )
    with pytest.raises(SpotifyInvalidResponseError):
        normalizer.normalize_album(
            SpotifyAlbumObject.model_validate(
                {"id": ALBUM_ID, "name": "", "total_tracks": 0}
            )
        )
