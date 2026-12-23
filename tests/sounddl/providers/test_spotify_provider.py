"""Spotify MetadataProvider adapter and foundation integration tests."""

from __future__ import annotations

import logging
from pathlib import Path

import httpx
import pytest

from modules.sounddl import RuntimeState, register
from modules.sounddl.providers.contracts import (
    DownloadProvider,
    MetadataProvider,
    SearchProvider,
)
from modules.sounddl.providers.models import (
    Capability,
    ProviderContext,
    ProviderMetadata,
    ProviderReference,
)
from modules.sounddl.providers.registry import ProviderRegistry
from modules.sounddl.spotify.errors import SpotifyConfigurationError
from modules.sounddl.spotify.models import (
    SpotifyAlbum,
    SpotifyArtist,
    SpotifyPlaylist,
    SpotifyProviderMetadata,
    SpotifyTrack,
)
from modules.sounddl.spotify.provider import (
    SpotifyMetadataProvider,
    create_spotify_metadata_provider,
)
from tests.sounddl.support.host import FakeClock, HostHarness
from tests.sounddl.support.spotify import (
    ALBUM_ID,
    ARTIST_ID,
    PLAYLIST_ID,
    TRACK_ID,
    album_object,
    artist_object,
    json_response,
    make_spotify_settings,
    make_spotify_stack,
    page,
    playlist_item,
    playlist_object,
    token_payload,
    track_object,
)


def _provider_handler(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path == "/api/token":
        return json_response(token_payload())
    if path == f"/v1/tracks/{TRACK_ID}":
        return json_response(track_object())
    if path == f"/v1/albums/{ALBUM_ID}":
        return json_response(album_object(total_tracks=1))
    if path == f"/v1/albums/{ALBUM_ID}/tracks":
        return json_response(
            page(
                [track_object(TRACK_ID, include_album=False, isrc=None)],
                total=1,
                offset=0,
                limit=50,
            )
        )
    if path == f"/v1/artists/{ARTIST_ID}":
        return json_response(artist_object())
    if path == f"/v1/playlists/{PLAYLIST_ID}":
        return json_response(playlist_object(total_items=1))
    if path == f"/v1/playlists/{PLAYLIST_ID}/items":
        return json_response(
            page(
                [playlist_item(track_object(TRACK_ID))],
                total=1,
                offset=0,
                limit=100,
            )
        )
    if path == "/v1/search":
        return json_response(
            {
                "tracks": page([track_object()], total=1, limit=10),
                "artists": page([artist_object()], total=1, limit=10),
                "albums": page([], total=0),
                "playlists": page([], total=0),
            }
        )
    raise AssertionError(f"unexpected request {request.url}")


async def test_spotify_provider_is_metadata_only_and_registers() -> None:
    stack = make_spotify_stack(_provider_handler)
    provider = SpotifyMetadataProvider(client=stack.client)
    registry = ProviderRegistry()
    try:
        descriptor = provider.descriptor
        assert descriptor.id == "spotify"
        assert descriptor.display_name == "Spotify"
        assert descriptor.capabilities == frozenset({Capability.METADATA})
        assert descriptor.requires_credentials is True
        assert isinstance(provider, MetadataProvider)
        assert not isinstance(provider, SearchProvider)
        assert not isinstance(provider, DownloadProvider)
        assert not hasattr(provider, "search")
        assert not hasattr(provider, "prepare")
        assert not hasattr(provider, "open")

        provider.register(registry)

        assert registry.ids() == ("spotify",)
        assert [entry.provider_id for entry in registry.list_providers(Capability.METADATA)] == [
            "spotify"
        ]
        assert registry.list_providers(Capability.SEARCH) == ()
        assert registry.list_providers(Capability.DOWNLOAD) == ()
    finally:
        await stack.aclose()


@pytest.mark.parametrize(
    ("reference", "expected_class", "field"),
    [
        (ProviderReference(kind="track", external_id=TRACK_ID), SpotifyTrack, "track"),
        (ProviderReference(kind="album", external_id=ALBUM_ID), SpotifyAlbum, "album"),
        (ProviderReference(kind="artist", external_id=ARTIST_ID), SpotifyArtist, "artist"),
        (
            ProviderReference(kind="playlist", external_id=PLAYLIST_ID),
            SpotifyPlaylist,
            "playlist",
        ),
    ],
)
async def test_metadata_provider_fetch_returns_rich_metadata(
    reference: ProviderReference,
    expected_class: type[object],
    field: str,
) -> None:
    stack = make_spotify_stack(_provider_handler)
    provider = SpotifyMetadataProvider(client=stack.client)
    try:
        result = await provider.fetch(reference, ProviderContext(request_id="req-1"))

        assert isinstance(result, ProviderMetadata)
        assert isinstance(result, SpotifyProviderMetadata)
        value = getattr(result, field)
        assert isinstance(value, expected_class)
        if field in {"track", "artist"}:
            assert result.tracks == ()
        else:
            assert len(result.tracks) == 1
        assert result.reference == reference
        assert result.provider_id == "spotify"
    finally:
        await stack.aclose()


async def test_provider_search_catalog_returns_normalized_results() -> None:
    stack = make_spotify_stack(_provider_handler)
    provider = SpotifyMetadataProvider(client=stack.client)
    try:
        results = await provider.search_catalog("found", types=("track", "artist"), limit=5)

        assert [track.title for track in results.tracks] == ["Test Track"]
        assert [artist.name for artist in results.artists] == ["Test Artist"]
        assert results.albums == ()
        assert results.playlists == ()
        search_request = next(
            request for request in stack.requests if request.url.path == "/v1/search"
        )
        assert search_request.url.params["type"] == "track,artist"
        assert search_request.url.params["limit"] == "5"
    finally:
        await stack.aclose()


def test_provider_factory_requires_enabled_and_complete_configuration() -> None:
    clock = FakeClock()
    logger = logging.getLogger("test")
    disabled = make_spotify_settings().model_copy(update={"enabled": False})
    with pytest.raises(SpotifyConfigurationError):
        create_spotify_metadata_provider(disabled, clock=clock, logger=logger)

    missing_secret = make_spotify_settings().model_copy(update={"client_secret": None})
    with pytest.raises(SpotifyConfigurationError):
        create_spotify_metadata_provider(missing_secret, clock=clock, logger=logger)


async def test_provider_factory_builds_a_working_adapter_with_injected_http_client() -> None:
    clock = FakeClock()
    logger = logging.getLogger("test")
    http_client = httpx.AsyncClient(transport=httpx.MockTransport(_provider_handler))
    try:
        provider = create_spotify_metadata_provider(
            make_spotify_settings(),
            clock=clock,
            logger=logger,
            http_client=http_client,
        )
        try:
            track = await provider.fetch_track(TRACK_ID)
            assert track.spotify_id == TRACK_ID
        finally:
            await provider.aclose()
    finally:
        await http_client.aclose()


async def test_bootstrap_register_auto_registers_configured_spotify(
    host: HostHarness,
    tmp_path: Path,
) -> None:
    config = tmp_path / "sounddl.ini"
    config.write_text("[main]\nenabled = true\n", encoding="utf-8")
    providers = tmp_path / "sounddl.providers.ini"
    providers.write_text(
        "\n".join(
            [
                "[spotify]",
                "enabled = true",
                "client_id = test-client-id",
                "client_secret = test-client-secret",
                "[direct]",
                "enabled = false",
            ]
        ),
        encoding="utf-8",
    )

    runtime = register(
        host.services,
        config_path=config,
        providers_config_path=providers,
    )

    initial_state = runtime.state
    assert initial_state is RuntimeState.CREATED
    assert runtime.providers.ids() == ("spotify",)
    assert host.lifecycle.startup_hooks == [runtime.start]
    assert len(host.lifecycle.shutdown_hooks) == 2
    assert "Spotify metadata provider registered" in host.logging.messages

    await host.lifecycle.run_startup()
    running_state = runtime.state
    assert running_state is RuntimeState.RUNNING
    await host.lifecycle.run_shutdown()
    assert runtime.state is RuntimeState.STOPPED
