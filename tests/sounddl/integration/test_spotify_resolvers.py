"""Integration-style resolver tests with a mocked Spotify HTTP transport."""

from __future__ import annotations

from collections.abc import Callable

import httpx

from modules.sounddl.spotify.models import SpotifyPlaylistSkippedItemReason
from modules.sounddl.spotify.normalizer import SpotifyMetadataNormalizer
from modules.sounddl.spotify.resolvers import (
    SpotifyAlbumResolver,
    SpotifyArtistResolver,
    SpotifyPlaylistResolver,
    SpotifyTrackResolver,
)
from tests.sounddl.support.spotify import (
    ALBUM_ID,
    ALT_TRACK_IDS,
    ARTIST_ID,
    PLAYLIST_ID,
    TRACK_ID,
    album_object,
    artist_object,
    json_response,
    make_spotify_stack,
    page,
    playlist_item,
    playlist_object,
    token_payload,
    track_object,
)

Handler = Callable[[httpx.Request], httpx.Response]


def _api_requests(requests: list[httpx.Request]) -> list[httpx.Request]:
    return [request for request in requests if request.url.path != "/api/token"]


async def test_track_resolver_normalizes_track() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/token":
            return json_response(token_payload())
        if request.url.path == f"/v1/tracks/{TRACK_ID}":
            return json_response(track_object())
        raise AssertionError(request.url)

    stack = make_spotify_stack(handler)
    try:
        resolver = SpotifyTrackResolver(stack.client, SpotifyMetadataNormalizer())
        track = await resolver.resolve(TRACK_ID)

        assert track.spotify_id == TRACK_ID
        assert track.title == "Test Track"
        assert track.isrc == "USABC1234567"
        assert track.album is not None and track.album.id == ALBUM_ID
        assert track.artwork
        assert len(_api_requests(stack.requests)) == 1
    finally:
        await stack.aclose()


async def test_album_resolver_fetches_all_track_pages_without_n_plus_one() -> None:
    first_two = [
        track_object(ALT_TRACK_IDS[0], name="One", include_album=False, isrc=None),
        track_object(ALT_TRACK_IDS[1], name="Two", include_album=False, isrc=None),
    ]
    third = track_object(ALT_TRACK_IDS[2], name="Three", include_album=False, isrc=None)

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/api/token":
            return json_response(token_payload())
        if path == f"/v1/albums/{ALBUM_ID}":
            return json_response(album_object(total_tracks=3))
        if path == f"/v1/albums/{ALBUM_ID}/tracks":
            offset = int(request.url.params.get("offset", "0"))
            assert request.url.params["limit"] == "50"
            if offset == 0:
                return json_response(
                    page(first_two, total=3, offset=0, limit=50, next_url="https://api.spotify.com/v1/next")
                )
            if offset == 2:
                return json_response(page([third], total=3, offset=2, limit=50, next_url=None))
        raise AssertionError(f"unexpected request: {request.url}")

    stack = make_spotify_stack(handler)
    try:
        resolver = SpotifyAlbumResolver(stack.client, SpotifyMetadataNormalizer())
        album = await resolver.resolve(ALBUM_ID)

        assert album.spotify_id == ALBUM_ID
        assert album.name == "Test Album"
        assert album.total_tracks == 3
        assert [track.title for track in album.tracks] == ["One", "Two", "Three"]
        assert all(track.album is not None and track.album.id == ALBUM_ID for track in album.tracks)
        assert all(track.release_date == "2024-05-01" for track in album.tracks)
        assert all(track.isrc is None for track in album.tracks)

        api = _api_requests(stack.requests)
        assert [request.url.path for request in api] == [
            f"/v1/albums/{ALBUM_ID}",
            f"/v1/albums/{ALBUM_ID}/tracks",
            f"/v1/albums/{ALBUM_ID}/tracks",
        ]
        assert [request.url.params["offset"] for request in api[1:]] == ["0", "2"]
        assert all("/v1/tracks/" not in request.url.path for request in stack.requests)
    finally:
        await stack.aclose()


async def test_album_resolver_stops_on_next_null() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/token":
            return json_response(token_payload())
        if request.url.path == f"/v1/albums/{ALBUM_ID}":
            return json_response(album_object(total_tracks=1))
        if request.url.path == f"/v1/albums/{ALBUM_ID}/tracks":
            return json_response(
                page(
                    [track_object(ALT_TRACK_IDS[0], name="Only", include_album=False, isrc=None)],
                    total=1,
                    offset=0,
                    limit=50,
                    next_url=None,
                )
            )
        raise AssertionError(request.url)

    stack = make_spotify_stack(handler)
    try:
        album = await SpotifyAlbumResolver(stack.client, SpotifyMetadataNormalizer()).resolve(ALBUM_ID)
        assert [track.title for track in album.tracks] == ["Only"]
        tracks_requests = [
            request
            for request in _api_requests(stack.requests)
            if request.url.path.endswith("/tracks")
        ]
        assert len(tracks_requests) == 1
    finally:
        await stack.aclose()


async def test_artist_resolver_works_when_genres_are_absent() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/token":
            return json_response(token_payload())
        if request.url.path == f"/v1/artists/{ARTIST_ID}":
            return json_response(artist_object(genres=None))
        raise AssertionError(request.url)

    stack = make_spotify_stack(handler)
    try:
        artist = await SpotifyArtistResolver(stack.client, SpotifyMetadataNormalizer()).resolve(
            ARTIST_ID
        )

        assert artist.spotify_id == ARTIST_ID
        assert artist.name == "Test Artist"
        assert artist.genres == ()
        assert artist.images[0].url == "https://i.scdn.co/image/test-artist"
        assert artist.external_url == f"https://open.spotify.com/artist/{ARTIST_ID}"
    finally:
        await stack.aclose()


async def test_playlist_resolver_paginates_and_collects_skipped_positions() -> None:
    first_page_entries = [
        playlist_item(track_object(TRACK_ID, name="Kept One")),
        playlist_item(None),
        playlist_item(
            {"id": "local-track", "name": "Local", "type": "track", "is_local": True},
            is_local=True,
        ),
        playlist_item({"id": "episode-1", "name": "Episode", "type": "episode"}),
    ]
    second_page_entries = [playlist_item(track_object(ALT_TRACK_IDS[0], name="Kept Two"))]

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/api/token":
            return json_response(token_payload())
        if path == f"/v1/playlists/{PLAYLIST_ID}":
            return json_response(playlist_object(total_items=5))
        if path == f"/v1/playlists/{PLAYLIST_ID}/items":
            offset = int(request.url.params.get("offset", "0"))
            assert request.url.params["limit"] == "100"
            if offset == 0:
                return json_response(
                    page(
                        first_page_entries,
                        total=5,
                        offset=0,
                        limit=100,
                        next_url="https://api.spotify.com/v1/next",
                    )
                )
            if offset == 4:
                return json_response(
                    page(second_page_entries, total=5, offset=4, limit=100, next_url=None)
                )
        raise AssertionError(f"unexpected request: {request.url}")

    stack = make_spotify_stack(handler)
    try:
        playlist = await SpotifyPlaylistResolver(
            stack.client,
            SpotifyMetadataNormalizer(),
        ).resolve(PLAYLIST_ID)

        assert playlist.spotify_id == PLAYLIST_ID
        assert playlist.total_tracks == 5
        assert playlist.name == "Test Playlist"
        assert playlist.owner is not None and playlist.owner.display_name == "Test Owner"
        assert playlist.snapshot_id == "snapshot-1"
        assert [track.title for track in playlist.tracks] == ["Kept One", "Kept Two"]
        assert [item.position for item in playlist.skipped_items] == [1, 2, 3]
        assert [item.reason for item in playlist.skipped_items] == [
            SpotifyPlaylistSkippedItemReason.UNAVAILABLE,
            SpotifyPlaylistSkippedItemReason.LOCAL,
            SpotifyPlaylistSkippedItemReason.NON_TRACK,
        ]

        api = _api_requests(stack.requests)
        assert [request.url.path for request in api] == [
            f"/v1/playlists/{PLAYLIST_ID}",
            f"/v1/playlists/{PLAYLIST_ID}/items",
            f"/v1/playlists/{PLAYLIST_ID}/items",
        ]
        assert [request.url.params["offset"] for request in api[1:]] == ["0", "4"]
        assert all(not request.url.path.endswith("/tracks") for request in stack.requests)
    finally:
        await stack.aclose()
