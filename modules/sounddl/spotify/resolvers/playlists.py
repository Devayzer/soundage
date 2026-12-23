"""Playlist resolver, including all paginated playlist items."""

from __future__ import annotations

from ..client import SpotifyClient
from ..models import SpotifyPlaylist, SpotifyPlaylistItemObject
from ..normalizer import SpotifyMetadataNormalizer

_PLAYLIST_ITEMS_LIMIT = 100


class SpotifyPlaylistResolver:
    def __init__(self, client: SpotifyClient, normalizer: SpotifyMetadataNormalizer) -> None:
        self._client = client
        self._normalizer = normalizer

    async def resolve(
        self,
        spotify_id: str,
        *,
        account_key: str | None = None,
        market: str | None = None,
    ) -> SpotifyPlaylist:
        raw_playlist = await self._client.get_playlist(
            spotify_id,
            market=market,
            account_key=account_key,
        )
        item_objects: list[SpotifyPlaylistItemObject] = []
        offset = 0
        total_tracks: int | None = None
        while True:
            page = await self._client.get_playlist_items(
                spotify_id,
                limit=_PLAYLIST_ITEMS_LIMIT,
                offset=offset,
                market=market,
                account_key=account_key,
            )
            if total_tracks is None:
                total_tracks = page.total
            item_objects.extend(page.items)
            if page.next is None or not page.items:
                break
            next_offset = offset + len(page.items)
            if next_offset <= offset:
                break
            offset = next_offset
            if page.total and offset >= page.total:
                break
        return self._normalizer.normalize_playlist(
            raw_playlist,
            item_objects,
            total_tracks=total_tracks,
        )
