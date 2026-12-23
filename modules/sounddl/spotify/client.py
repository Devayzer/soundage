"""Async Spotify Web API client with bounded concurrency, retry and caching."""

from __future__ import annotations

import asyncio
import copy
import hashlib
import logging
import random
import re
from collections.abc import Awaitable, Callable, Sequence
from collections.abc import Mapping
from datetime import datetime, timedelta
from typing import Any, TypeVar, cast

import httpx
from pydantic import BaseModel, ValidationError

from ..config.provider_settings import SpotifyProviderSettings
from ..core.clock import Clock
from .auth import SpotifyAuthManager
from .cache import SpotifyCache, make_spotify_cache_key
from .errors import (
    SpotifyAccessDeniedError,
    SpotifyAuthenticationError,
    SpotifyBadRequestError,
    SpotifyInvalidRequestError,
    SpotifyInvalidResponseError,
    SpotifyNetworkError,
    SpotifyNotFoundError,
    SpotifyQuotaExceededError,
    SpotifyRateLimitedError,
    SpotifyRequestError,
    SpotifyUnavailableError,
)
from .models import (
    SpotifyAlbumObject,
    SpotifyArtistObject,
    SpotifyPlaylistItemPage,
    SpotifyPlaylistObject,
    SpotifySearchResponse,
    SpotifySearchType,
    SpotifyTrackObject,
    SpotifyTrackPage,
)
from .rate_limit import SpotifyRateLimiter, backoff_delay, parse_retry_after
from .url_parser import validate_spotify_id

_T = TypeVar("_T", bound=BaseModel)
_MARKET_RE = re.compile(r"^[A-Za-z]{2}$")
_ALBUM_TRACKS_PAGE_LIMIT = 50
_PLAYLIST_ITEMS_PAGE_LIMIT = 100
_SEARCH_PAGE_LIMIT = 10


async def _async_sleep(seconds: float) -> None:
    await asyncio.sleep(seconds)


def _validate_response(model: type[_T], payload: dict[str, Any], *, label: str) -> _T:
    try:
        return model.model_validate(payload)
    except ValidationError as exc:
        errors: list[dict[str, str]] = []
        for item in exc.errors():
            errors.append(
                {
                    "loc": ".".join(str(part) for part in item.get("loc", ())),
                    "type": str(item.get("type", "value_error")),
                }
            )
        raise SpotifyInvalidResponseError(
            f"Spotify returned unexpected {label} data",
            details={"endpoint": label, "errors": errors},
        ) from exc


def _json_object(response: httpx.Response) -> dict[str, Any] | None:
    try:
        payload: Any = response.json()
    except ValueError:
        return None
    if isinstance(payload, dict):
        return cast(dict[str, Any], payload)
    return None


def _extract_reason(payload: object) -> str | None:
    if not isinstance(payload, dict):
        return None
    error = payload.get("error")
    if isinstance(error, dict):
        reason = error.get("reason")
        return reason if isinstance(reason, str) else None
    reason = payload.get("reason")
    return reason if isinstance(reason, str) else None


class SpotifyClient:
    """Thin async Spotify Web API client.

    It uses only the official ``api.spotify.com`` endpoints derived from the
    configured base URL. User-provided URLs never reach this layer: callers
    must pass validated Spotify IDs.
    """

    def __init__(
        self,
        *,
        settings: SpotifyProviderSettings,
        auth_manager: SpotifyAuthManager,
        clock: Clock,
        http_client: httpx.AsyncClient | None = None,
        cache: SpotifyCache | None = None,
        rate_limiter: SpotifyRateLimiter | None = None,
        sleep: Callable[[float], Awaitable[None]] | None = None,
        rng: random.Random | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self._settings = settings
        self._auth = auth_manager
        self._clock = clock
        self._http_client = http_client if http_client is not None else httpx.AsyncClient(
            timeout=httpx.Timeout(
                float(settings.read_timeout_seconds),
                connect=float(settings.connect_timeout_seconds),
            ),
        )
        self._owns_http_client = http_client is None
        self._cache = cache if cache is not None else SpotifyCache(
            ttl_seconds=settings.cache_ttl_seconds,
            max_entries=settings.cache_max_entries,
            clock=clock,
        )
        self._rate_limiter = rate_limiter if rate_limiter is not None else SpotifyRateLimiter(
            settings.max_concurrent_requests
        )
        self._sleep = sleep if sleep is not None else _async_sleep
        self._rng = rng
        self._logger = logger if logger is not None else logging.getLogger(__name__)
        self._max_retries = max(0, settings.max_rate_limit_retries)
        self._quota_blocked_until: datetime | None = None

    @property
    def settings(self) -> SpotifyProviderSettings:
        return self._settings

    @property
    def auth_manager(self) -> SpotifyAuthManager:
        return self._auth

    @property
    def cache(self) -> SpotifyCache:
        return self._cache

    async def aclose(self) -> None:
        if self._owns_http_client:
            await self._http_client.aclose()

    async def search(
        self,
        query: str,
        *,
        types: Sequence[SpotifySearchType | str] | None = None,
        limit: int = _SEARCH_PAGE_LIMIT,
        offset: int = 0,
        market: str | None = None,
        account_key: str | None = None,
    ) -> SpotifySearchResponse:
        text = query.strip()
        if not 1 <= len(text) <= 250:
            raise SpotifyInvalidRequestError("Spotify search query must be 1..250 characters")
        selected = self.normalize_search_types(types)
        if not 1 <= limit <= _SEARCH_PAGE_LIMIT:
            raise SpotifyInvalidRequestError("Spotify search limit must be between 1 and 10")
        if offset < 0 or offset + limit > 1000:
            raise SpotifyInvalidRequestError("Spotify search offset is out of range")
        params: dict[str, str | int] = {
            "q": text,
            "type": ",".join(item.value for item in selected),
            "limit": limit,
            "offset": offset,
        }
        resolved_market = self._resolve_market(market)
        if resolved_market is not None:
            params["market"] = resolved_market
        payload = await self._get_json("/search", params, account_key=account_key)
        return _validate_response(SpotifySearchResponse, payload, label="search")

    async def get_track(
        self,
        spotify_id: str,
        *,
        market: str | None = None,
        account_key: str | None = None,
    ) -> SpotifyTrackObject:
        track_id = validate_spotify_id(spotify_id)
        params = self._market_params(market)
        payload = await self._get_json(f"/tracks/{track_id}", params, account_key=account_key)
        return _validate_response(SpotifyTrackObject, payload, label="track")

    async def get_album(
        self,
        spotify_id: str,
        *,
        market: str | None = None,
        account_key: str | None = None,
    ) -> SpotifyAlbumObject:
        album_id = validate_spotify_id(spotify_id)
        params = self._market_params(market)
        payload = await self._get_json(f"/albums/{album_id}", params, account_key=account_key)
        return _validate_response(SpotifyAlbumObject, payload, label="album")

    async def get_album_tracks(
        self,
        spotify_id: str,
        *,
        limit: int = _ALBUM_TRACKS_PAGE_LIMIT,
        offset: int = 0,
        market: str | None = None,
        account_key: str | None = None,
    ) -> SpotifyTrackPage:
        album_id = validate_spotify_id(spotify_id)
        if not 1 <= limit <= _ALBUM_TRACKS_PAGE_LIMIT:
            raise SpotifyInvalidRequestError("Spotify album tracks limit must be between 1 and 50")
        if offset < 0:
            raise SpotifyInvalidRequestError("Spotify offset must not be negative")
        params: dict[str, str | int] = {"limit": limit, "offset": offset}
        resolved_market = self._resolve_market(market)
        if resolved_market is not None:
            params["market"] = resolved_market
        payload = await self._get_json(
            f"/albums/{album_id}/tracks",
            params,
            account_key=account_key,
        )
        return _validate_response(SpotifyTrackPage, payload, label="album tracks")

    async def get_artist(
        self,
        spotify_id: str,
        *,
        account_key: str | None = None,
    ) -> SpotifyArtistObject:
        artist_id = validate_spotify_id(spotify_id)
        payload = await self._get_json(f"/artists/{artist_id}", None, account_key=account_key)
        return _validate_response(SpotifyArtistObject, payload, label="artist")

    async def get_playlist(
        self,
        spotify_id: str,
        *,
        market: str | None = None,
        account_key: str | None = None,
    ) -> SpotifyPlaylistObject:
        playlist_id = validate_spotify_id(spotify_id)
        params = self._market_params(market)
        payload = await self._get_json(f"/playlists/{playlist_id}", params, account_key=account_key)
        return _validate_response(SpotifyPlaylistObject, payload, label="playlist")

    async def get_playlist_items(
        self,
        spotify_id: str,
        *,
        limit: int = _PLAYLIST_ITEMS_PAGE_LIMIT,
        offset: int = 0,
        market: str | None = None,
        account_key: str | None = None,
    ) -> SpotifyPlaylistItemPage:
        playlist_id = validate_spotify_id(spotify_id)
        if not 1 <= limit <= _PLAYLIST_ITEMS_PAGE_LIMIT:
            raise SpotifyInvalidRequestError(
                "Spotify playlist items limit must be between 1 and 100"
            )
        if offset < 0:
            raise SpotifyInvalidRequestError("Spotify offset must not be negative")
        params: dict[str, str | int] = {"limit": limit, "offset": offset}
        resolved_market = self._resolve_market(market)
        if resolved_market is not None:
            params["market"] = resolved_market
        payload = await self._get_json(
            f"/playlists/{playlist_id}/items",
            params,
            account_key=account_key,
        )
        return _validate_response(SpotifyPlaylistItemPage, payload, label="playlist items")

    def normalize_search_types(
        self,
        types: Sequence[SpotifySearchType | str] | None,
    ) -> tuple[SpotifySearchType, ...]:
        raw_types: Sequence[SpotifySearchType | str] = (
            tuple(SpotifySearchType) if types is None else types
        )
        selected: list[SpotifySearchType] = []
        for item in raw_types:
            try:
                parsed = item if isinstance(item, SpotifySearchType) else SpotifySearchType(str(item).casefold())
            except ValueError as exc:
                raise SpotifyInvalidRequestError("Unsupported Spotify search type") from exc
            if parsed not in selected:
                selected.append(parsed)
        if not selected:
            raise SpotifyInvalidRequestError("At least one Spotify search type is required")
        return tuple(selected)

    def _resolve_market(self, market: str | None) -> str | None:
        value = self._settings.market if market is None else market
        if value is None:
            return None
        if not _MARKET_RE.fullmatch(value):
            raise SpotifyInvalidRequestError("Spotify market must be a two-letter country code")
        return value.upper()

    def _market_params(self, market: str | None) -> dict[str, str]:
        resolved = self._resolve_market(market)
        return {} if resolved is None else {"market": resolved}

    def _api_url(self, path: str) -> str:
        if not path.startswith("/") or "://" in path or ".." in path:
            raise SpotifyInvalidRequestError("Invalid Spotify API path")
        return self._settings.api_base_url.rstrip("/") + path

    async def _get_json(
        self,
        path: str,
        params: Mapping[str, str | int] | None = None,
        *,
        account_key: str | None = None,
    ) -> dict[str, Any]:
        url = self._api_url(path)
        query: dict[str, str | int] = dict(params or {})
        scope = (
            "app"
            if account_key is None
            else "user:" + hashlib.sha256(account_key.encode("utf-8")).hexdigest()
        )
        cache_key = make_spotify_cache_key(
            credential_scope=scope,
            method="GET",
            url=url,
            params=query,
        )
        cached = self._cache.get(cache_key)
        if isinstance(cached, dict):
            return cast(dict[str, Any], copy.deepcopy(cached))

        force_token_refresh = False
        auth_retried = False
        retries = 0
        while True:
            self._raise_if_quota_blocked()
            token = await self._auth.get_access_token(
                account_key=account_key,
                force_refresh=force_token_refresh,
            )
            force_token_refresh = False
            headers = {
                "Authorization": f"Bearer {token}",
                "Accept": "application/json",
                "User-Agent": "SoundDL/0.1.0",
            }
            try:
                async with self._rate_limiter.slot():
                    response = await self._http_client.get(
                        url,
                        params=query or None,
                        headers=headers,
                    )
            except httpx.RequestError as exc:
                if retries < self._max_retries:
                    await self._sleep(backoff_delay(retries, rng=self._rng))
                    retries += 1
                    continue
                raise SpotifyNetworkError(
                    "Could not reach the Spotify Web API",
                    details={"error_type": type(exc).__name__},
                ) from exc

            status = response.status_code
            if status == 401 and not auth_retried:
                auth_retried = True
                force_token_refresh = True
                continue
            if status == 401:
                raise SpotifyAuthenticationError(
                    "Spotify rejected the access token after a refresh attempt",
                    status_code=status,
                )
            if status == 200:
                payload = self._decode_json(response)
                self._cache.set(cache_key, copy.deepcopy(payload))
                return payload
            reason = _extract_reason(_json_object(response))
            details: dict[str, object] | None = {"reason": reason} if reason is not None else None
            retry_after = self._retry_after_for(response)
            if status == 429 and reason == "QUOTA_EXCEEDED":
                cooldown = retry_after if retry_after is not None else 60.0
                self._quota_blocked_until = self._clock.now() + timedelta(seconds=cooldown)
                raise SpotifyQuotaExceededError(
                    "Spotify quota is exhausted; do not retry automatically",
                    status_code=status,
                    retry_after=retry_after,
                    details=details,
                )
            if status == 429:
                if retries < self._max_retries:
                    await self._sleep(
                        backoff_delay(retries, rng=self._rng, retry_after=retry_after)
                    )
                    retries += 1
                    continue
                raise SpotifyRateLimitedError(
                    "Spotify rate limit reached and retries were exhausted",
                    status_code=status,
                    retry_after=retry_after,
                    details=details,
                )
            if 500 <= status < 600:
                if retries < self._max_retries:
                    await self._sleep(
                        backoff_delay(retries, rng=self._rng, retry_after=retry_after)
                    )
                    retries += 1
                    continue
                raise SpotifyUnavailableError(
                    "Spotify is temporarily unavailable",
                    status_code=status,
                    retry_after=retry_after,
                    details=details,
                )
            if status == 400:
                raise SpotifyBadRequestError(
                    "Spotify rejected the request as invalid",
                    status_code=status,
                    details=details,
                )
            if status == 403:
                raise SpotifyAccessDeniedError(
                    "Spotify denied access to the requested resource",
                    status_code=status,
                    details=details,
                )
            if status == 404:
                raise SpotifyNotFoundError(
                    "Spotify reports that the requested resource does not exist or is unavailable",
                    status_code=status,
                    details=details,
                )
            raise SpotifyRequestError(
                "Spotify request failed",
                status_code=status,
                details=details,
            )

    def _raise_if_quota_blocked(self) -> None:
        if self._quota_blocked_until is None:
            return
        remaining = (self._quota_blocked_until - self._clock.now()).total_seconds()
        if remaining <= 0:
            self._quota_blocked_until = None
            return
        raise SpotifyQuotaExceededError(
            "Spotify quota is exhausted; requests are paused until the cooldown ends",
            status_code=429,
            retry_after=remaining,
        )

    def _decode_json(self, response: httpx.Response) -> dict[str, Any]:
        payload = _json_object(response)
        if payload is None:
            raise SpotifyInvalidResponseError(
                "Spotify returned a response that is not a JSON object",
                details={"status_code": response.status_code},
            )
        return payload

    def _retry_after_for(self, response: httpx.Response) -> float | None:
        return parse_retry_after(
            response.headers.get("Retry-After"),
            now=self._clock.now(),
        )
