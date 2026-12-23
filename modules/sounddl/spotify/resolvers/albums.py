"""Album resolver, including all paginated album tracks."""

from __future__ import annotations

from ..client import SpotifyClient
from ..models import SpotifyAlbum, SpotifyTrackObject
from ..normalizer import SpotifyMetadataNormalizer

_ALBUM_TRACKS_LIMIT = 50


class SpotifyAlbumResolver:
    def __init__(self, client: SpotifyClient, normalizer: SpotifyMetadataNormalizer) -> None:
        self._client = client
        self._normalizer = normalizer

    async def resolve(
        self,
        spotify_id: str,
        *,
        account_key: str | None = None,
        market: str | None = None,
    ) -> SpotifyAlbum:
        raw_album = await self._client.get_album(
            spotify_id,
            market=market,
            account_key=account_key,
        )
        track_objects: list[SpotifyTrackObject] = []
        offset = 0
        while True:
            page = await self._client.get_album_tracks(
                spotify_id,
                limit=_ALBUM_TRACKS_LIMIT,
                offset=offset,
                market=market,
                account_key=account_key,
            )
            track_objects.extend(page.items)
            if page.next is None or not page.items:
                break
            next_offset = offset + len(page.items)
            if next_offset <= offset:
                break
            offset = next_offset
            if page.total and offset >= page.total:
                break
        return self._normalizer.normalize_album(raw_album, track_objects)
