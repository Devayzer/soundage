"""Spotify Web API client tests against httpx.MockTransport (no real network)."""

from __future__ import annotations

import asyncio
import random
from collections.abc import Callable

import httpx
import pytest

from modules.sounddl.spotify.auth import SpotifyAuthManager, SpotifyTokenManager
from modules.sounddl.spotify.cache import SpotifyCache
from modules.sounddl.spotify.client import SpotifyClient
from modules.sounddl.spotify.errors import (
    SpotifyAccessDeniedError,
    SpotifyAuthenticationError,
    SpotifyBadRequestError,
    SpotifyInvalidReferenceError,
    SpotifyInvalidRequestError,
    SpotifyInvalidResponseError,
    SpotifyNetworkError,
    SpotifyNotFoundError,
    SpotifyQuotaExceededError,
    SpotifyRateLimitedError,
    SpotifyUnavailableError,
)
from tests.sounddl.support.host import FakeClock
from tests.sounddl.support.spotify import (
    ALBUM_ID,
    ALT_TRACK_IDS,
    ARTIST_ID,
    PLAYLIST_ID,
    TRACK_ID,
    album_object,
    artist_object,
    json_response,
    make_spotify_settings,
    make_spotify_stack,
    page,
    playlist_object,
    token_payload,
    track_object,
)

Handler = Callable[[httpx.Request], httpx.Response]


def _is_token(request: httpx.Request) -> bool:
    return request.url.path == "/api/token"


def _api_requests(requests: list[httpx.Request]) -> list[httpx.Request]:
    return [request for request in requests if not _is_token(request)]


def _token_requests(requests: list[httpx.Request]) -> list[httpx.Request]:
    return [request for request in requests if _is_token(request)]


async def test_get_track_authenticates_sends_market_and_uses_cache() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if _is_token(request):
            return json_response(token_payload(access_token="app-token"))
        if request.url.path == f"/v1/tracks/{TRACK_ID}":
            return json_response(track_object())
        raise AssertionError(f"unexpected request: {request.url}")

    stack = make_spotify_stack(handler, settings=make_spotify_settings(market="us"))
    try:
        raw = await stack.client.get_track(TRACK_ID)

        assert raw.id == TRACK_ID
        assert raw.name == "Test Track"
        assert raw.album is not None and raw.album.id == ALBUM_ID
        token_request = _token_requests(stack.requests)[0]
        api_request = _api_requests(stack.requests)[0]
        assert api_request.url.host == "api.spotify.com"
        assert api_request.url.path == f"/v1/tracks/{TRACK_ID}"
        assert api_request.url.params["market"] == "US"
        assert api_request.headers["Authorization"] == "Bearer app-token"
        assert api_request.headers["Accept"] == "application/json"
        assert token_request.headers.get("Authorization", "").startswith("Basic ")

        again = await stack.client.get_track(TRACK_ID)
        assert again.id == TRACK_ID
        assert len(_api_requests(stack.requests)) == 1

        stack.clock.advance(301)
        await stack.client.get_track(TRACK_ID)
        assert len(_api_requests(stack.requests)) == 2
        assert len(_token_requests(stack.requests)) == 1
    finally:
        await stack.aclose()


async def test_401_triggers_single_token_refresh_and_retry() -> None:
    token_calls = 0
    api_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal token_calls, api_calls
        if _is_token(request):
            token_calls += 1
            return json_response(token_payload(access_token=f"token-{token_calls}"))
        api_calls += 1
        if request.headers["Authorization"] == "Bearer token-1":
            return json_response({"error": {"status": 401, "message": "expired"}}, status=401)
        return json_response(track_object())

    stack = make_spotify_stack(handler)
    try:
        raw = await stack.client.get_track(TRACK_ID)
        assert raw.id == TRACK_ID
        assert token_calls == 2
        assert api_calls == 2
        assert _api_requests(stack.requests)[1].headers["Authorization"] == "Bearer token-2"
        assert stack.sleep_calls == []
    finally:
        await stack.aclose()


async def test_second_401_after_refresh_is_not_retried() -> None:
    token_calls = 0
    api_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal token_calls, api_calls
        if _is_token(request):
            token_calls += 1
            return json_response(token_payload(access_token=f"token-{token_calls}"))
        api_calls += 1
        return json_response({"error": {"status": 401, "message": "denied"}}, status=401)

    stack = make_spotify_stack(handler)
    try:
        with pytest.raises(SpotifyAuthenticationError) as caught:
            await stack.client.get_track(TRACK_ID)
        assert caught.value.status_code == 401
        assert token_calls == 2
        assert api_calls == 2
    finally:
        await stack.aclose()


@pytest.mark.parametrize(
    ("status", "error_type", "code"),
    [
        (400, SpotifyBadRequestError, "spotify_bad_request"),
        (403, SpotifyAccessDeniedError, "spotify_access_denied"),
        (404, SpotifyNotFoundError, "spotify_not_found"),
    ],
)
async def test_non_retryable_http_errors_are_mapped(
    status: int,
    error_type: type[Exception],
    code: str,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if _is_token(request):
            return json_response(token_payload())
        return json_response(
            {"error": {"status": status, "message": "error", "reason": "test_reason"}},
            status=status,
        )

    stack = make_spotify_stack(handler)
    try:
        with pytest.raises(error_type) as caught:
            await stack.client.get_track(TRACK_ID)
        assert caught.value.code == code  # type: ignore[attr-defined]
        assert caught.value.status_code == status  # type: ignore[attr-defined]
        assert caught.value.details["reason"] == "test_reason"  # type: ignore[attr-defined]
        assert len(_api_requests(stack.requests)) == 1
        assert stack.sleep_calls == []
    finally:
        await stack.aclose()


async def test_rate_limit_retries_honor_retry_after_then_succeed() -> None:
    api_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal api_calls
        if _is_token(request):
            return json_response(token_payload())
        api_calls += 1
        if api_calls == 1:
            return json_response(
                {"error": {"status": 429, "message": "Too many requests"}},
                status=429,
                headers={"Retry-After": "1.5"},
            )
        return json_response(track_object())

    stack = make_spotify_stack(handler, settings=make_spotify_settings(max_rate_limit_retries=2))
    try:
        raw = await stack.client.get_track(TRACK_ID)
        assert raw.id == TRACK_ID
        assert api_calls == 2
        assert stack.sleep_calls == [1.5]
    finally:
        await stack.aclose()


async def test_rate_limit_retries_exhausted() -> None:
    api_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal api_calls
        if _is_token(request):
            return json_response(token_payload())
        api_calls += 1
        return json_response(
            {"error": {"status": 429, "message": "Too many requests"}},
            status=429,
            headers={"Retry-After": "1"},
        )

    stack = make_spotify_stack(handler, settings=make_spotify_settings(max_rate_limit_retries=2))
    try:
        with pytest.raises(SpotifyRateLimitedError) as caught:
            await stack.client.get_track(TRACK_ID)
        assert api_calls == 3
        assert stack.sleep_calls == [1.0, 1.0]
        assert caught.value.status_code == 429
        assert caught.value.retry_after == 1.0
    finally:
        await stack.aclose()


async def test_quota_exceeded_is_never_retried_and_blocks_further_requests() -> None:
    api_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal api_calls
        if _is_token(request):
            return json_response(token_payload())
        api_calls += 1
        if api_calls == 1:
            return json_response(
                {
                    "error": {
                        "status": 429,
                        "message": "Too many requests",
                        "reason": "QUOTA_EXCEEDED",
                    }
                },
                status=429,
                headers={"Retry-After": "30"},
            )
        return json_response(album_object())

    stack = make_spotify_stack(handler, settings=make_spotify_settings(max_rate_limit_retries=5))
    try:
        with pytest.raises(SpotifyQuotaExceededError) as caught:
            await stack.client.get_track(TRACK_ID)
        assert caught.value.status_code == 429
        assert caught.value.retry_after == 30.0
        assert api_calls == 1
        assert stack.sleep_calls == []

        with pytest.raises(SpotifyQuotaExceededError) as blocked:
            await stack.client.get_album(ALBUM_ID)
        assert blocked.value.retry_after is not None and blocked.value.retry_after > 0
        assert api_calls == 1

        stack.clock.advance(31)
        raw = await stack.client.get_album(ALBUM_ID)
        assert raw.id == ALBUM_ID
        assert api_calls == 2
    finally:
        await stack.aclose()


async def test_5xx_is_retried_with_jittered_backoff_then_succeeds() -> None:
    api_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal api_calls
        if _is_token(request):
            return json_response(token_payload())
        api_calls += 1
        if api_calls == 1:
            return json_response({"error": "temporary"}, status=503)
        return json_response(track_object())

    stack = make_spotify_stack(handler, settings=make_spotify_settings(max_rate_limit_retries=2))
    try:
        raw = await stack.client.get_track(TRACK_ID)
        assert raw.id == TRACK_ID
        assert api_calls == 2
        assert len(stack.sleep_calls) == 1
        assert 0 < stack.sleep_calls[0] <= 0.5
    finally:
        await stack.aclose()


async def test_5xx_exhaustion_raises_unavailable() -> None:
    api_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal api_calls
        if _is_token(request):
            return json_response(token_payload())
        api_calls += 1
        return json_response({"error": "temporary"}, status=500)

    stack = make_spotify_stack(handler, settings=make_spotify_settings(max_rate_limit_retries=1))
    try:
        with pytest.raises(SpotifyUnavailableError) as caught:
            await stack.client.get_track(TRACK_ID)
        assert api_calls == 2
        assert caught.value.status_code == 500
    finally:
        await stack.aclose()


async def test_network_errors_are_retried_then_succeed() -> None:
    api_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal api_calls
        if _is_token(request):
            return json_response(token_payload())
        api_calls += 1
        if api_calls == 1:
            raise httpx.ReadTimeout("timed out", request=request)
        return json_response(track_object())

    stack = make_spotify_stack(handler, settings=make_spotify_settings(max_rate_limit_retries=1))
    try:
        raw = await stack.client.get_track(TRACK_ID)
        assert raw.id == TRACK_ID
        assert api_calls == 2
        assert len(stack.sleep_calls) == 1
    finally:
        await stack.aclose()


async def test_network_error_exhaustion_raises_network_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if _is_token(request):
            return json_response(token_payload())
        raise httpx.ConnectError("offline", request=request)

    stack = make_spotify_stack(handler, settings=make_spotify_settings(max_rate_limit_retries=1))
    try:
        with pytest.raises(SpotifyNetworkError):
            await stack.client.get_track(TRACK_ID)
        assert len(_api_requests(stack.requests)) == 2
    finally:
        await stack.aclose()


async def test_search_request_shape_and_validation() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if _is_token(request):
            return json_response(token_payload())
        return json_response(
            {"tracks": page([track_object()], total=1, limit=10), "albums": page([], total=0)}
        )

    stack = make_spotify_stack(handler)
    try:
        await stack.client.search("test query")
        request = _api_requests(stack.requests)[0]
        assert request.url.path == "/v1/search"
        assert request.url.params["q"] == "test query"
        assert request.url.params["type"] == "track,album,artist,playlist"
        assert request.url.params["limit"] == "10"
        assert request.url.params["offset"] == "0"
        assert "market" not in request.url.params

        await stack.client.search(
            "other",
            types=("track", "album"),
            limit=5,
            offset=3,
            market="de",
        )
        second = _api_requests(stack.requests)[1]
        assert second.url.params["type"] == "track,album"
        assert second.url.params["limit"] == "5"
        assert second.url.params["offset"] == "3"
        assert second.url.params["market"] == "DE"

        count_before = len(stack.requests)
        for bad_call in (
            lambda: stack.client.search("", limit=1),
            lambda: stack.client.search("x", limit=11),
            lambda: stack.client.search("x", limit=1, offset=1000),
            lambda: stack.client.search("x", types=("episode",)),
            lambda: stack.client.search("x", types=()),
            lambda: stack.client.get_track("invalid"),
            lambda: stack.client.get_album_tracks(ALBUM_ID, limit=51),
            lambda: stack.client.get_playlist_items(PLAYLIST_ID, limit=101),
        ):
            with pytest.raises((SpotifyInvalidRequestError, SpotifyInvalidReferenceError)):
                await bad_call()
        assert len(stack.requests) == count_before
    finally:
        await stack.aclose()


async def test_invalid_response_payload_raises_typed_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if _is_token(request):
            return json_response(token_payload())
        return json_response({"not": "a track"})

    stack = make_spotify_stack(handler)
    try:
        with pytest.raises(SpotifyInvalidResponseError) as caught:
            await stack.client.get_track(TRACK_ID)
        assert caught.value.details["endpoint"] == "track"
        assert caught.value.details["errors"]
        assert "access-token" not in str(caught.value)
    finally:
        await stack.aclose()


async def test_album_artist_and_playlist_endpoints_use_correct_paths_and_limits() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if _is_token(request):
            return json_response(token_payload())
        path = request.url.path
        if path == f"/v1/albums/{ALBUM_ID}":
            return json_response(album_object())
        if path == f"/v1/albums/{ALBUM_ID}/tracks":
            return json_response(page([track_object(include_album=False, isrc=None)], total=1, limit=50))
        if path == f"/v1/artists/{ARTIST_ID}":
            return json_response(artist_object())
        if path == f"/v1/playlists/{PLAYLIST_ID}":
            return json_response(playlist_object())
        if path == f"/v1/playlists/{PLAYLIST_ID}/items":
            return json_response(page([], total=0, limit=100))
        raise AssertionError(f"unexpected path {path}")

    stack = make_spotify_stack(handler)
    try:
        album = await stack.client.get_album(ALBUM_ID)
        assert album.id == ALBUM_ID
        page_ = await stack.client.get_album_tracks(ALBUM_ID)
        assert len(page_.items) == 1
        artist = await stack.client.get_artist(ARTIST_ID)
        assert artist.id == ARTIST_ID
        playlist = await stack.client.get_playlist(PLAYLIST_ID)
        assert playlist.id == PLAYLIST_ID
        items = await stack.client.get_playlist_items(PLAYLIST_ID)
        assert items.items == ()
        paths = [request.url.path for request in _api_requests(stack.requests)]
        assert paths == [
            f"/v1/albums/{ALBUM_ID}",
            f"/v1/albums/{ALBUM_ID}/tracks",
            f"/v1/artists/{ARTIST_ID}",
            f"/v1/playlists/{PLAYLIST_ID}",
            f"/v1/playlists/{PLAYLIST_ID}/items",
        ]
        album_tracks_request = _api_requests(stack.requests)[1]
        assert album_tracks_request.url.params["limit"] == "50"
        playlist_items_request = _api_requests(stack.requests)[4]
        assert playlist_items_request.url.params["limit"] == "100"
    finally:
        await stack.aclose()


async def test_concurrent_api_requests_are_bounded() -> None:
    settings = make_spotify_settings(max_concurrent_requests=2)
    clock = FakeClock()
    incoming = 0
    peak = 0
    api_count = 0

    async def async_handler(request: httpx.Request) -> httpx.Response:
        nonlocal incoming, peak, api_count
        if request.url.path == "/api/token":
            return json_response(token_payload(access_token="app-token"))
        api_count += 1
        incoming += 1
        peak = max(peak, incoming)
        await asyncio.sleep(0.02)
        incoming -= 1
        track_id = request.url.path.rsplit("/", 1)[-1]
        return json_response(track_object(track_id=track_id))

    http_client = httpx.AsyncClient(transport=httpx.MockTransport(async_handler))
    token_manager = SpotifyTokenManager(settings, clock=clock, http_client=http_client)
    auth_manager = SpotifyAuthManager(settings, token_manager, clock=clock)
    client = SpotifyClient(
        settings=settings,
        auth_manager=auth_manager,
        clock=clock,
        http_client=http_client,
        cache=SpotifyCache(ttl_seconds=0, max_entries=100, clock=clock),
        sleep=lambda seconds: asyncio.sleep(0),
        rng=random.Random(1),
    )
    try:
        ids = [TRACK_ID, *ALT_TRACK_IDS]
        results = await asyncio.gather(*(client.get_track(item) for item in ids))
        assert len(results) == len(ids)
        assert api_count == len(ids)
        assert peak <= settings.max_concurrent_requests
        assert peak >= 2
    finally:
        await client.aclose()
        await auth_manager.aclose()
        await http_client.aclose()
