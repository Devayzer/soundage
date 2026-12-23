"""Spotify adapter implementing the existing MetadataProvider capability."""

from __future__ import annotations

import logging
from collections.abc import Sequence

import httpx

from ..config.provider_settings import SpotifyProviderSettings
from ..core.clock import Clock
from ..core.secret_store import SecretStore
from ..providers.contracts import MetadataProvider
from ..providers.models import (
    Capability,
    ProviderContext,
    ProviderDescriptor,
    ProviderMetadata,
    ProviderReference,
)
from ..providers.registry import ProviderRegistry
from .auth import SpotifyAuthManager, SpotifyTokenManager
from .client import SpotifyClient
from .errors import SpotifyConfigurationError, SpotifyInvalidRequestError
from .models import (
    SpotifyAlbum,
    SpotifyArtist,
    SpotifyPlaylist,
    SpotifyProviderMetadata,
    SpotifySearchResults,
    SpotifySearchType,
    SpotifyTrack,
)
from .normalizer import SpotifyMetadataNormalizer
from .resolvers import (
    SpotifyAlbumResolver,
    SpotifyArtistResolver,
    SpotifyPlaylistResolver,
    SpotifyTrackResolver,
)


class SpotifyMetadataProvider:
    """Spotify metadata adapter registered as an existing ``MetadataProvider``.

    It deliberately implements no SearchProvider and no DownloadProvider.
    ``search_catalog`` is an auxiliary method of the Spotify metadata engine,
    not an audio search-capability implementation.
    """

    def __init__(
        self,
        *,
        client: SpotifyClient,
        normalizer: SpotifyMetadataNormalizer | None = None,
    ) -> None:
        self._client = client
        self._normalizer = normalizer if normalizer is not None else SpotifyMetadataNormalizer()
        self._descriptor = ProviderDescriptor(
            id="spotify",
            display_name="Spotify",
            capabilities=frozenset({Capability.METADATA}),
            config_section="spotify",
            requires_credentials=True,
            contract_version="1.0",
        )
        self._track_resolver = SpotifyTrackResolver(client, self._normalizer)
        self._album_resolver = SpotifyAlbumResolver(client, self._normalizer)
        self._artist_resolver = SpotifyArtistResolver(client, self._normalizer)
        self._playlist_resolver = SpotifyPlaylistResolver(client, self._normalizer)

    @property
    def descriptor(self) -> ProviderDescriptor:
        return self._descriptor

    @property
    def client(self) -> SpotifyClient:
        return self._client

    @property
    def normalizer(self) -> SpotifyMetadataNormalizer:
        return self._normalizer

    def register(self, registry: ProviderRegistry) -> None:
        registry.register(self._descriptor, self)

    async def aclose(self) -> None:
        await self._client.aclose()
        await self._client.auth_manager.aclose()

    async def fetch(
        self,
        reference: ProviderReference,
        context: ProviderContext,
    ) -> ProviderMetadata:
        account_key = context.credential_scope or None
        if reference.kind == "track":
            track = await self.fetch_track(reference.external_id, account_key=account_key)
            return SpotifyProviderMetadata(
                provider_id="spotify",
                reference=reference,
                track=track,
            )
        if reference.kind == "album":
            album = await self.fetch_album(reference.external_id, account_key=account_key)
            return SpotifyProviderMetadata(
                provider_id="spotify",
                reference=reference,
                tracks=album.tracks,
                album=album,
            )
        if reference.kind == "artist":
            artist = await self.fetch_artist(reference.external_id, account_key=account_key)
            return SpotifyProviderMetadata(
                provider_id="spotify",
                reference=reference,
                artist=artist,
            )
        if reference.kind == "playlist":
            playlist = await self.fetch_playlist(reference.external_id, account_key=account_key)
            return SpotifyProviderMetadata(
                provider_id="spotify",
                reference=reference,
                tracks=playlist.tracks,
                playlist=playlist,
            )
        raise SpotifyInvalidRequestError("Unsupported Spotify reference kind")

    async def fetch_track(
        self,
        spotify_id: str,
        *,
        account_key: str | None = None,
        market: str | None = None,
    ) -> SpotifyTrack:
        return await self._track_resolver.resolve(
            spotify_id,
            account_key=account_key,
            market=market,
        )

    async def fetch_album(
        self,
        spotify_id: str,
        *,
        account_key: str | None = None,
        market: str | None = None,
    ) -> SpotifyAlbum:
        return await self._album_resolver.resolve(
            spotify_id,
            account_key=account_key,
            market=market,
        )

    async def fetch_artist(
        self,
        spotify_id: str,
        *,
        account_key: str | None = None,
    ) -> SpotifyArtist:
        return await self._artist_resolver.resolve(spotify_id, account_key=account_key)

    async def fetch_playlist(
        self,
        spotify_id: str,
        *,
        account_key: str | None = None,
        market: str | None = None,
    ) -> SpotifyPlaylist:
        return await self._playlist_resolver.resolve(
            spotify_id,
            account_key=account_key,
            market=market,
        )

    async def search_catalog(
        self,
        query: str,
        *,
        types: Sequence[SpotifySearchType | str] | None = None,
        limit: int = 10,
        offset: int = 0,
        market: str | None = None,
        account_key: str | None = None,
    ) -> SpotifySearchResults:
        raw = await self._client.search(
            query,
            types=types,
            limit=limit,
            offset=offset,
            market=market,
            account_key=account_key,
        )
        selected = self._client.normalize_search_types(types)
        return self._normalizer.normalize_search(raw, query=query, types=selected)


def create_spotify_metadata_provider(
    settings: SpotifyProviderSettings,
    *,
    clock: Clock,
    logger: logging.Logger,
    secret_store: SecretStore | None = None,
    http_client: httpx.AsyncClient | None = None,
) -> SpotifyMetadataProvider:
    """Build a configured Spotify provider without performing any network I/O."""
    if not settings.enabled:
        raise SpotifyConfigurationError("Spotify provider is disabled")
    missing = settings.missing_required_credentials
    if missing:
        raise SpotifyConfigurationError(
            "Spotify provider configuration is incomplete: " + ", ".join(missing)
        )
    token_manager = SpotifyTokenManager(
        settings,
        clock=clock,
        secret_store=secret_store,
        http_client=http_client,
        logger=logger,
    )
    auth_manager = SpotifyAuthManager(
        settings,
        token_manager,
        clock=clock,
        logger=logger,
    )
    client = SpotifyClient(
        settings=settings,
        auth_manager=auth_manager,
        clock=clock,
        http_client=http_client,
        logger=logger,
    )
    return SpotifyMetadataProvider(client=client)


__all__ = [
    "MetadataProvider",
    "SpotifyMetadataProvider",
    "create_spotify_metadata_provider",
]
