"""Track resolver."""

from __future__ import annotations

from ..client import SpotifyClient
from ..models import SpotifyTrack
from ..normalizer import SpotifyMetadataNormalizer


class SpotifyTrackResolver:
    def __init__(self, client: SpotifyClient, normalizer: SpotifyMetadataNormalizer) -> None:
        self._client = client
        self._normalizer = normalizer

    async def resolve(
        self,
        spotify_id: str,
        *,
        account_key: str | None = None,
        market: str | None = None,
    ) -> SpotifyTrack:
        raw = await self._client.get_track(
            spotify_id,
            market=market,
            account_key=account_key,
        )
        return self._normalizer.normalize_track(raw)
