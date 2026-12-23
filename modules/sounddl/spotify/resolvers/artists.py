"""Artist resolver."""

from __future__ import annotations

from ..client import SpotifyClient
from ..models import SpotifyArtist
from ..normalizer import SpotifyMetadataNormalizer


class SpotifyArtistResolver:
    def __init__(self, client: SpotifyClient, normalizer: SpotifyMetadataNormalizer) -> None:
        self._client = client
        self._normalizer = normalizer

    async def resolve(
        self,
        spotify_id: str,
        *,
        account_key: str | None = None,
    ) -> SpotifyArtist:
        raw = await self._client.get_artist(spotify_id, account_key=account_key)
        return self._normalizer.normalize_artist(raw)
