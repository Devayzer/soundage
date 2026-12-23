"""Synthetic Spotify responses and a fully mocked HTTP stack for tests."""

from __future__ import annotations

import base64
import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qs

import httpx
from pydantic import SecretStr

from modules.sounddl.config.provider_settings import SpotifyProviderSettings
from modules.sounddl.spotify.auth import SpotifyAuthManager, SpotifyTokenManager
from modules.sounddl.spotify.cache import SpotifyCache
from modules.sounddl.spotify.client import SpotifyClient
from tests.sounddl.support.host import FakeClock

TRACK_ID = "4uLU6hMCjMI75M1A2tKUQC"
ALBUM_ID = "4aawyAB9vmqN3uQ7FjRGTy"
ARTIST_ID = "0OdUWJ0sBjDrqHygGUXeCF"
PLAYLIST_ID = "37i9dQZF1DXcBWIGoYBM5M"
ALT_TRACK_IDS = (
    "11dFghVXANMlKmJXsNCbNl",
    "1301WleyT98MSxVHPZCA6M",
    "2up3OPMp9Tb4dAKM2erWXQ",
    "512ojhOuo1ktJprKbVcKyQ",
    "6akEvsycLGftJxYudPjmqK",
)


def make_spotify_settings(
    *,
    user_authentication: bool = False,
    redirect_uri: str | None = "http://localhost:8080/spotify/callback",
    scopes: tuple[str, ...] = ("playlist-read-private",),
    cache_ttl_seconds: int = 300,
    max_rate_limit_retries: int = 3,
    max_concurrent_requests: int = 4,
    market: str | None = None,
) -> SpotifyProviderSettings:
    return SpotifyProviderSettings(
        enabled=True,
        client_id="test-client-id",
        client_secret=SecretStr("test-client-secret"),
        user_authentication=user_authentication,
        redirect_uri=redirect_uri,
        scopes=scopes,
        market=market,
        cache_ttl_seconds=cache_ttl_seconds,
        max_rate_limit_retries=max_rate_limit_retries,
        max_concurrent_requests=max_concurrent_requests,
    )


def token_payload(
    *,
    access_token: str = "test-access-token",
    expires_in: int = 3600,
    refresh_token: str | None = None,
    scope: str | None = None,
    token_type: str = "Bearer",
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "access_token": access_token,
        "token_type": token_type,
        "expires_in": expires_in,
    }
    if refresh_token is not None:
        payload["refresh_token"] = refresh_token
    if scope is not None:
        payload["scope"] = scope
    return payload


def json_response(payload: object, status: int = 200, headers: dict[str, str] | None = None) -> httpx.Response:
    return httpx.Response(status, json=payload, headers=headers)


def parse_form(request: httpx.Request) -> dict[str, str]:
    parsed = parse_qs(request.content.decode("utf-8"))
    return {key: values[0] for key, values in parsed.items()}


def basic_auth_credentials(request: httpx.Request) -> tuple[str, str]:
    header = request.headers.get("Authorization", "")
    scheme, _, encoded = header.partition(" ")
    assert scheme == "Basic"
    decoded = base64.b64decode(encoded).decode("utf-8")
    client_id, _, secret = decoded.partition(":")
    return client_id, secret


def image(
    url: str = "https://i.scdn.co/image/test-640",
    *,
    width: int | None = 640,
    height: int | None = 640,
) -> dict[str, Any]:
    return {"url": url, "width": width, "height": height}


def artist_ref(artist_id: str = ARTIST_ID, name: str = "Test Artist") -> dict[str, Any]:
    return {
        "id": artist_id,
        "name": name,
        "uri": f"spotify:artist:{artist_id}",
        "type": "artist",
    }


def track_object(
    track_id: str = TRACK_ID,
    *,
    name: str = "Test Track",
    isrc: str | None = "USABC1234567",
    include_album: bool = True,
    album_id: str = ALBUM_ID,
    album_name: str = "Test Album",
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "id": track_id,
        "name": name,
        "type": "track",
        "is_local": False,
        "duration_ms": 210000,
        "track_number": 1,
        "disc_number": 1,
        "explicit": False,
        "artists": [artist_ref()],
        "external_urls": {"spotify": f"https://open.spotify.com/track/{track_id}"},
    }
    if include_album:
        payload["album"] = {
            "id": album_id,
            "name": album_name,
            "album_type": "album",
            "release_date": "2024-05-01",
            "release_date_precision": "day",
            "artists": [artist_ref()],
            "images": [image()],
            "external_urls": {"spotify": f"https://open.spotify.com/album/{album_id}"},
        }
    if isrc is not None:
        payload["external_ids"] = {"isrc": isrc}
    return payload


def album_object(
    album_id: str = ALBUM_ID,
    *,
    name: str = "Test Album",
    total_tracks: int = 3,
    release_date: str = "2024-05-01",
) -> dict[str, Any]:
    return {
        "id": album_id,
        "name": name,
        "album_type": "album",
        "total_tracks": total_tracks,
        "release_date": release_date,
        "release_date_precision": "day",
        "artists": [artist_ref()],
        "images": [image()],
        "external_urls": {"spotify": f"https://open.spotify.com/album/{album_id}"},
    }


def artist_object(
    artist_id: str = ARTIST_ID,
    *,
    name: str = "Test Artist",
    genres: list[str] | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "id": artist_id,
        "name": name,
        "type": "artist",
        "images": [image("https://i.scdn.co/image/test-artist")],
        "external_urls": {"spotify": f"https://open.spotify.com/artist/{artist_id}"},
    }
    if genres is not None:
        payload["genres"] = genres
    return payload


def playlist_object(
    playlist_id: str = PLAYLIST_ID,
    *,
    name: str = "Test Playlist",
    total_items: int = 5,
) -> dict[str, Any]:
    return {
        "id": playlist_id,
        "name": name,
        "description": "Synthetic playlist",
        "owner": {
            "id": "test-owner",
            "display_name": "Test Owner",
            "external_urls": {"spotify": "https://open.spotify.com/user/test-owner"},
        },
        "images": [image("https://i.scdn.co/image/test-playlist")],
        "snapshot_id": "snapshot-1",
        "external_urls": {"spotify": f"https://open.spotify.com/playlist/{playlist_id}"},
        "items": {"total": total_items},
    }


def playlist_item(
    payload: dict[str, Any] | None,
    *,
    is_local: bool = False,
    legacy: bool = False,
) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "added_at": "2024-01-01T00:00:00Z",
        "is_local": is_local,
    }
    if legacy:
        entry["track"] = payload
    else:
        entry["item"] = payload
    return entry


def page(
    items: list[dict[str, Any]],
    *,
    total: int,
    offset: int = 0,
    limit: int = 100,
    next_url: str | None = None,
) -> dict[str, Any]:
    return {
        "href": "https://api.spotify.com/v1/test",
        "items": items,
        "limit": limit,
        "next": next_url,
        "offset": offset,
        "previous": None,
        "total": total,
    }


@dataclass(slots=True)
class SpotifyStack:
    settings: SpotifyProviderSettings
    clock: FakeClock
    secret_store: Any
    http_client: httpx.AsyncClient
    token_manager: SpotifyTokenManager
    auth_manager: SpotifyAuthManager
    client: SpotifyClient
    requests: list[httpx.Request]
    sleep_calls: list[float]

    async def aclose(self) -> None:
        await self.client.aclose()
        await self.auth_manager.aclose()
        await self.http_client.aclose()


def make_spotify_stack(
    handler: Callable[[httpx.Request], httpx.Response],
    *,
    settings: SpotifyProviderSettings | None = None,
    clock: FakeClock | None = None,
    secret_store: Any | None = None,
    cache: SpotifyCache | None = None,
) -> SpotifyStack:
    resolved_settings = settings if settings is not None else make_spotify_settings()
    resolved_clock = clock if clock is not None else FakeClock()
    requests: list[httpx.Request] = []
    sleep_calls: list[float] = []

    def recording_handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return handler(request)

    http_client = httpx.AsyncClient(transport=httpx.MockTransport(recording_handler))

    async def fake_sleep(seconds: float) -> None:
        sleep_calls.append(seconds)

    token_manager = SpotifyTokenManager(
        resolved_settings,
        clock=resolved_clock,
        secret_store=secret_store,
        http_client=http_client,
        sleep=fake_sleep,
        rng=random.Random(1234),
    )
    auth_manager = SpotifyAuthManager(
        resolved_settings,
        token_manager,
        clock=resolved_clock,
    )
    client = SpotifyClient(
        settings=resolved_settings,
        auth_manager=auth_manager,
        clock=resolved_clock,
        http_client=http_client,
        cache=cache,
        sleep=fake_sleep,
        rng=random.Random(4321),
    )
    return SpotifyStack(
        settings=resolved_settings,
        clock=resolved_clock,
        secret_store=secret_store,
        http_client=http_client,
        token_manager=token_manager,
        auth_manager=auth_manager,
        client=client,
        requests=requests,
        sleep_calls=sleep_calls,
    )
