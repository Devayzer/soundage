"""Spotify OAuth: Client Credentials, Authorization Code with PKCE and tokens.

Only official OAuth flows are used:

* app-only public catalog access via Client Credentials;
* user access via Authorization Code with PKCE (the verifier never leaves the
  backend and the client secret is not involved in this flow).

User tokens are persisted through the host-provided ``SecretStore`` only.
No token or client secret is ever written to SoundDL logs.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
import random
import secrets
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from urllib.parse import urlencode

import httpx
from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError

from ..config.provider_settings import SpotifyProviderSettings
from ..core.clock import Clock
from ..core.secret_store import SecretStore
from .errors import (
    SpotifyAuthError,
    SpotifyAuthStateError,
    SpotifyAuthenticationRequiredError,
    SpotifyConfigurationError,
    SpotifyInvalidClientError,
    SpotifyInvalidResponseError,
    SpotifyNetworkError,
    SpotifyQuotaExceededError,
    SpotifyRateLimitedError,
    SpotifyReauthenticationRequiredError,
    SpotifyRequestError,
    SpotifyUnavailableError,
)
from .models import SpotifyAuthorizationRequest, SpotifyAuthorizationResult
from .rate_limit import backoff_delay, parse_retry_after

_TOKEN_REFRESH_MARGIN = timedelta(seconds=60)
_PENDING_AUTH_TTL = timedelta(minutes=10)
_TOKEN_STORE_PREFIX = "sounddl.spotify.user."


async def _async_sleep(seconds: float) -> None:
    await asyncio.sleep(seconds)


def _b64url_without_padding(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def create_pkce_verifier() -> str:
    """Create a 43..128-char PKCE verifier from RFC 7636's allowed alphabet."""
    return secrets.token_urlsafe(64)


def create_pkce_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return _b64url_without_padding(digest)


def _secret_store_key(account_key: str) -> str:
    digest = hashlib.sha256(account_key.encode("utf-8")).hexdigest()
    return _TOKEN_STORE_PREFIX + digest


@dataclass(frozen=True, slots=True)
class _TokenState:
    access_token: SecretStr
    expires_at: datetime
    scopes: tuple[str, ...] = ()
    refresh_token: SecretStr | None = None
    token_type: str = "Bearer"


@dataclass(frozen=True, slots=True, repr=False)
class _PendingAuthorization:
    account_key: str
    code_verifier: str
    redirect_uri: str
    scopes: tuple[str, ...]
    expires_at: datetime


class _TokenResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    access_token: SecretStr
    token_type: str = "Bearer"
    expires_in: int = Field(gt=0)
    refresh_token: SecretStr | None = None
    scope: str | None = None


def _serialize_tokens(state: _TokenState) -> str:
    payload: dict[str, object] = {
        "version": 1,
        "access_token": state.access_token.get_secret_value(),
        "refresh_token": (
            state.refresh_token.get_secret_value() if state.refresh_token is not None else None
        ),
        "expires_at": state.expires_at.isoformat(),
        "scopes": list(state.scopes),
        "token_type": state.token_type,
    }
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def _deserialize_tokens(raw: str) -> _TokenState:
    try:
        payload = json.loads(raw)
        if not isinstance(payload, dict) or payload.get("version") != 1:
            raise ValueError("unsupported token payload")
        access = payload.get("access_token")
        refresh = payload.get("refresh_token")
        expires_raw = payload.get("expires_at")
        scopes_raw = payload.get("scopes", [])
        token_type = payload.get("token_type", "Bearer")
        if not isinstance(access, str) or not access:
            raise ValueError("missing access token")
        if refresh is not None and not isinstance(refresh, str):
            raise ValueError("invalid refresh token")
        if not isinstance(expires_raw, str):
            raise ValueError("missing expiry")
        if not isinstance(scopes_raw, list) or not all(isinstance(item, str) for item in scopes_raw):
            raise ValueError("invalid scopes")
        if not isinstance(token_type, str):
            raise ValueError("invalid token type")
        expires_at = datetime.fromisoformat(expires_raw)
    except (TypeError, ValueError) as exc:
        raise SpotifyReauthenticationRequiredError(
            "Stored Spotify authorization is unreadable; authorize the account again",
            details={"reason": "invalid_stored_credentials"},
        ) from exc
    if expires_at.tzinfo is None:
        raise SpotifyReauthenticationRequiredError(
            "Stored Spotify authorization is unreadable; authorize the account again",
            details={"reason": "invalid_stored_credentials"},
        )
    return _TokenState(
        access_token=SecretStr(access),
        refresh_token=SecretStr(refresh) if refresh is not None else None,
        expires_at=expires_at,
        scopes=tuple(scopes_raw),
        token_type=token_type,
    )


def _json_object(response: httpx.Response) -> object | None:
    try:
        payload: object = response.json()
    except ValueError:
        return None
    return payload


def _error_reason(payload: object) -> str | None:
    if not isinstance(payload, dict):
        return None
    error = payload.get("error")
    if isinstance(error, dict):
        reason = error.get("reason")
        if isinstance(reason, str):
            return reason
        return None
    reason = payload.get("reason")
    return reason if isinstance(reason, str) else None


class SpotifyTokenManager:
    """Owns OAuth token acquisition, refresh, expiry and secure persistence."""

    def __init__(
        self,
        settings: SpotifyProviderSettings,
        *,
        clock: Clock,
        secret_store: SecretStore | None = None,
        http_client: httpx.AsyncClient | None = None,
        sleep: Callable[[float], Awaitable[None]] | None = None,
        rng: random.Random | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self._settings = settings
        self._clock = clock
        self._secret_store = secret_store
        self._sleep = sleep if sleep is not None else _async_sleep
        self._rng = rng
        self._logger = logger if logger is not None else logging.getLogger(__name__)
        self._owns_http_client = http_client is None
        self._http_client = http_client if http_client is not None else httpx.AsyncClient(
            timeout=httpx.Timeout(
                float(settings.read_timeout_seconds),
                connect=float(settings.connect_timeout_seconds),
            ),
        )
        self._app_state: _TokenState | None = None
        self._user_states: dict[str, _TokenState] = {}
        self._app_lock = asyncio.Lock()
        self._user_locks: dict[str, asyncio.Lock] = {}

    @property
    def settings(self) -> SpotifyProviderSettings:
        return self._settings

    async def aclose(self) -> None:
        if self._owns_http_client:
            await self._http_client.aclose()

    def _token_endpoint(self) -> str:
        return self._settings.accounts_base_url.rstrip("/") + "/api/token"

    def _is_expiring(self, state: _TokenState) -> bool:
        return state.expires_at <= self._clock.now() + _TOKEN_REFRESH_MARGIN

    def _user_lock(self, account_key: str) -> asyncio.Lock:
        lock = self._user_locks.get(account_key)
        if lock is None:
            lock = asyncio.Lock()
            self._user_locks[account_key] = lock
        return lock

    async def get_app_token(self, *, force_refresh: bool = False) -> str:
        """Return a Client Credentials app access token."""
        settings = self._settings
        if not settings.client_id or settings.client_secret is None:
            raise SpotifyConfigurationError(
                "Spotify client_id and client_secret are required for app access"
            )
        secret = settings.client_secret.get_secret_value()
        if not secret:
            raise SpotifyConfigurationError(
                "Spotify client_id and client_secret are required for app access"
            )
        async with self._app_lock:
            if not force_refresh and self._app_state is not None and not self._is_expiring(
                self._app_state
            ):
                return self._app_state.access_token.get_secret_value()
            basic = base64.b64encode(
                f"{settings.client_id}:{secret}".encode("utf-8")
            ).decode("ascii")
            response = await self._request_token(
                {"grant_type": "client_credentials"},
                headers={"Authorization": f"Basic {basic}"},
            )
            state = self._state_from_response(response)
            self._app_state = state
            self._logger.debug("Spotify app access token refreshed")
            return state.access_token.get_secret_value()

    async def exchange_pkce_code(
        self,
        *,
        account_key: str,
        code: str,
        code_verifier: str,
        redirect_uri: str,
        requested_scopes: Sequence[str] = (),
    ) -> datetime:
        """Exchange an authorization code using PKCE and persist the token set."""
        if self._secret_store is None:
            raise SpotifyConfigurationError(
                "A host SecretStore is required to persist Spotify user tokens"
            )
        self._require_client_id()
        async with self._user_lock(account_key):
            response = await self._request_token(
                {
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": redirect_uri,
                    "client_id": self._settings.client_id or "",
                    "code_verifier": code_verifier,
                }
            )
            if response.refresh_token is None or not response.refresh_token.get_secret_value():
                raise SpotifyInvalidResponseError(
                    "Spotify authorization response did not include a refresh token"
                )
            state = self._state_from_response(
                response,
                scopes=tuple(requested_scopes),
            )
            await self._persist_user_state(account_key, state)
            self._user_states[account_key] = state
            return state.expires_at

    async def get_user_access_token(
        self,
        account_key: str,
        *,
        force_refresh: bool = False,
    ) -> str:
        if not account_key.strip():
            raise SpotifyAuthenticationRequiredError(
                "A non-empty account key is required for Spotify user authorization"
            )
        async with self._user_lock(account_key):
            state = await self._load_user_state(account_key)
            if state is None:
                raise SpotifyAuthenticationRequiredError(
                    "Spotify user authorization is required",
                    details={"reason": "missing_user_authorization"},
                )
            if not force_refresh and not self._is_expiring(state):
                return state.access_token.get_secret_value()
            refreshed = await self._refresh_user_state(account_key, state)
            return refreshed.access_token.get_secret_value()

    async def get_user_token_expiry(self, account_key: str) -> datetime | None:
        state = await self._load_user_state(account_key)
        return None if state is None else state.expires_at

    async def clear_user_tokens(self, account_key: str) -> None:
        async with self._user_lock(account_key):
            await self._clear_user_state(account_key)

    async def _load_user_state(self, account_key: str) -> _TokenState | None:
        cached = self._user_states.get(account_key)
        if cached is not None:
            return cached
        if self._secret_store is None:
            return None
        try:
            raw = await self._secret_store.get(_secret_store_key(account_key))
        except Exception as exc:  # noqa: BLE001 - host error must not expose secrets
            raise SpotifyAuthError(
                "Unable to read Spotify authorization from the host secret store"
            ) from exc
        if raw is None:
            return None
        state = _deserialize_tokens(raw)
        self._user_states[account_key] = state
        return state

    async def _refresh_user_state(
        self,
        account_key: str,
        state: _TokenState,
    ) -> _TokenState:
        if state.refresh_token is None:
            await self._clear_user_state(account_key)
            raise SpotifyReauthenticationRequiredError(
                "Spotify authorization cannot be refreshed; authorize the account again"
            )
        self._require_client_id()
        try:
            response = await self._request_token(
                {
                    "grant_type": "refresh_token",
                    "refresh_token": state.refresh_token.get_secret_value(),
                    "client_id": self._settings.client_id or "",
                }
            )
        except SpotifyReauthenticationRequiredError:
            await self._clear_user_state(account_key)
            raise
        refreshed = self._state_from_response(
            response,
            refresh_fallback=state.refresh_token,
            scopes=state.scopes,
        )
        await self._persist_user_state(account_key, refreshed)
        self._user_states[account_key] = refreshed
        return refreshed

    async def _persist_user_state(self, account_key: str, state: _TokenState) -> None:
        if self._secret_store is None:
            raise SpotifyConfigurationError(
                "A host SecretStore is required to persist Spotify user tokens"
            )
        try:
            await self._secret_store.set(_secret_store_key(account_key), _serialize_tokens(state))
        except Exception as exc:  # noqa: BLE001 - never include secret payload
            raise SpotifyAuthError(
                "Unable to store Spotify authorization securely using the host secret store"
            ) from exc

    async def _clear_user_state(self, account_key: str) -> None:
        self._user_states.pop(account_key, None)
        if self._secret_store is None:
            return
        try:
            await self._secret_store.delete(_secret_store_key(account_key))
        except Exception:  # noqa: BLE001 - local invalidation must still complete
            self._logger.warning("Could not remove stored Spotify tokens for a user")

    def _require_client_id(self) -> None:
        if not self._settings.client_id:
            raise SpotifyConfigurationError("Spotify client_id is not configured")

    def _state_from_response(
        self,
        response: _TokenResponse,
        *,
        refresh_fallback: SecretStr | None = None,
        scopes: Sequence[str] = (),
    ) -> _TokenState:
        if response.token_type.casefold() != "bearer":
            raise SpotifyInvalidResponseError("Spotify returned an unsupported token type")
        access = response.access_token.get_secret_value()
        if not access:
            raise SpotifyInvalidResponseError("Spotify returned an empty access token")
        refresh = response.refresh_token if response.refresh_token is not None else refresh_fallback
        if refresh is not None and not refresh.get_secret_value():
            refresh = refresh_fallback
        granted = tuple(response.scope.split()) if response.scope else tuple(scopes)
        return _TokenState(
            access_token=SecretStr(access),
            refresh_token=refresh,
            expires_at=self._clock.now() + timedelta(seconds=response.expires_in),
            scopes=granted,
            token_type="Bearer",
        )

    async def _request_token(
        self,
        data: Mapping[str, str],
        *,
        headers: Mapping[str, str] | None = None,
    ) -> _TokenResponse:
        url = self._token_endpoint()
        request_headers = {"Accept": "application/json", **(dict(headers) if headers else {})}
        retries = 0
        max_retries = max(0, self._settings.max_rate_limit_retries)
        while True:
            try:
                response = await self._http_client.post(
                    url,
                    data=dict(data),
                    headers=request_headers,
                )
            except httpx.RequestError as exc:
                if retries < max_retries:
                    await self._sleep(backoff_delay(retries, rng=self._rng))
                    retries += 1
                    continue
                raise SpotifyNetworkError(
                    "Could not reach the Spotify token endpoint",
                    details={"error_type": type(exc).__name__},
                ) from exc

            status = response.status_code
            payload = _json_object(response)
            if status == 200:
                return self._parse_token_response(payload)
            if status == 429:
                retry_after = parse_retry_after(
                    response.headers.get("Retry-After"),
                    now=self._clock.now(),
                )
                if _error_reason(payload) == "QUOTA_EXCEEDED":
                    raise SpotifyQuotaExceededError(
                        "Spotify token quota is exhausted; retry later",
                        status_code=status,
                        retry_after=retry_after,
                    )
                if retries < max_retries:
                    await self._sleep(
                        backoff_delay(retries, rng=self._rng, retry_after=retry_after)
                    )
                    retries += 1
                    continue
                raise SpotifyRateLimitedError(
                    "Spotify token endpoint rate limit reached",
                    status_code=status,
                    retry_after=retry_after,
                )
            if 500 <= status < 600:
                if retries < max_retries:
                    retry_after = parse_retry_after(
                        response.headers.get("Retry-After"),
                        now=self._clock.now(),
                    )
                    await self._sleep(
                        backoff_delay(retries, rng=self._rng, retry_after=retry_after)
                    )
                    retries += 1
                    continue
                raise SpotifyUnavailableError(
                    "Spotify token endpoint is temporarily unavailable",
                    status_code=status,
                )
            if status == 400:
                self._raise_token_error(payload, status)
            raise SpotifyRequestError(
                "Spotify token request failed",
                status_code=status,
                details={"reason": _error_reason(payload)},
            )

    def _parse_token_response(self, payload: object) -> _TokenResponse:
        if not isinstance(payload, dict):
            raise SpotifyInvalidResponseError("Spotify token endpoint returned non-JSON data")
        try:
            return _TokenResponse.model_validate(payload)
        except ValidationError as exc:
            raise SpotifyInvalidResponseError(
                "Spotify token endpoint returned an unexpected response",
            ) from exc

    def _raise_token_error(self, payload: object, status: int) -> None:
        error_code: str | None = None
        if isinstance(payload, dict):
            raw_error = payload.get("error")
            if isinstance(raw_error, str):
                error_code = raw_error
        if error_code == "invalid_grant":
            raise SpotifyReauthenticationRequiredError(
                "Spotify authorization has expired or was revoked; authorize again",
                details={"oauth_error": "invalid_grant"},
            )
        if error_code == "invalid_client":
            raise SpotifyInvalidClientError(
                "Spotify rejected the configured client credentials",
                details={"oauth_error": "invalid_client"},
            )
        raise SpotifyAuthError(
            "Spotify token request was rejected",
            details={"oauth_error": error_code or "unknown", "status_code": status},
        )


class SpotifyAuthManager:
    """High-level Spotify authentication facade and PKCE authorization flow."""

    def __init__(
        self,
        settings: SpotifyProviderSettings,
        token_manager: SpotifyTokenManager,
        *,
        clock: Clock,
        logger: logging.Logger | None = None,
    ) -> None:
        self._settings = settings
        self._token_manager = token_manager
        self._clock = clock
        self._logger = logger if logger is not None else logging.getLogger(__name__)
        self._pending: dict[str, _PendingAuthorization] = {}

    @property
    def token_manager(self) -> SpotifyTokenManager:
        return self._token_manager

    async def aclose(self) -> None:
        await self._token_manager.aclose()

    async def get_access_token(
        self,
        *,
        account_key: str | None = None,
        force_refresh: bool = False,
    ) -> str:
        if account_key is None:
            return await self._token_manager.get_app_token(force_refresh=force_refresh)
        return await self._token_manager.get_user_access_token(
            account_key,
            force_refresh=force_refresh,
        )

    def begin_authorization(
        self,
        account_key: str,
        *,
        scopes: Sequence[str] | None = None,
    ) -> SpotifyAuthorizationRequest:
        """Create a one-time PKCE authorization URL and remember its verifier."""
        if not account_key.strip():
            raise SpotifyAuthStateError("A non-empty account key is required")
        if not self._settings.user_authentication:
            raise SpotifyConfigurationError(
                "Spotify user authorization is disabled in provider settings"
            )
        if not self._settings.client_id or not self._settings.redirect_uri:
            raise SpotifyConfigurationError(
                "Spotify client_id and redirect_uri are required for PKCE authorization"
            )
        self._drop_expired()
        chosen_scopes = self._normalize_scopes(scopes)
        state = secrets.token_urlsafe(32)
        verifier = create_pkce_verifier()
        challenge = create_pkce_challenge(verifier)
        expires_at = self._clock.now() + _PENDING_AUTH_TTL
        self._pending[state] = _PendingAuthorization(
            account_key=account_key,
            code_verifier=verifier,
            redirect_uri=self._settings.redirect_uri,
            scopes=chosen_scopes,
            expires_at=expires_at,
        )
        params = {
            "client_id": self._settings.client_id,
            "response_type": "code",
            "redirect_uri": self._settings.redirect_uri,
            "state": state,
            "code_challenge_method": "S256",
            "code_challenge": challenge,
        }
        if chosen_scopes:
            params["scope"] = " ".join(chosen_scopes)
        authorization_url = (
            self._settings.accounts_base_url.rstrip("/") + "/authorize?" + urlencode(params)
        )
        return SpotifyAuthorizationRequest(
            authorization_url=authorization_url,
            state=state,
            code_challenge=challenge,
            scopes=chosen_scopes,
            expires_at=expires_at,
        )

    async def complete_authorization(self, code: str, state: str) -> SpotifyAuthorizationResult:
        """Validate callback state, exchange the code and persist user tokens."""
        if not code.strip() or not state:
            raise SpotifyAuthStateError("Authorization callback is missing code or state")
        self._drop_expired()
        pending = self._pending.pop(state, None)
        if pending is None:
            raise SpotifyAuthStateError(
                "Unknown or already used Spotify authorization state; restart authorization"
            )
        if self._clock.now() >= pending.expires_at:
            raise SpotifyAuthStateError("Spotify authorization request has expired")
        expires_at = await self._token_manager.exchange_pkce_code(
            account_key=pending.account_key,
            code=code,
            code_verifier=pending.code_verifier,
            redirect_uri=pending.redirect_uri,
            requested_scopes=pending.scopes,
        )
        for other_state, other in list(self._pending.items()):
            if other.account_key == pending.account_key:
                del self._pending[other_state]
        return SpotifyAuthorizationResult(
            account_key=pending.account_key,
            scopes=pending.scopes,
            expires_at=expires_at,
        )

    async def disconnect(self, account_key: str) -> None:
        """Forget local tokens for an account; the user may revoke access in Spotify."""
        await self._token_manager.clear_user_tokens(account_key)
        for state, pending in list(self._pending.items()):
            if pending.account_key == account_key:
                del self._pending[state]

    def _normalize_scopes(self, scopes: Sequence[str] | None) -> tuple[str, ...]:
        raw = self._settings.scopes if scopes is None else tuple(scopes)
        normalized: list[str] = []
        for scope in raw:
            cleaned = scope.strip()
            if not cleaned:
                continue
            if any(character.isspace() for character in cleaned):
                raise SpotifyConfigurationError("Spotify scope names must not contain spaces")
            if cleaned not in normalized:
                normalized.append(cleaned)
        return tuple(normalized)

    def _drop_expired(self) -> None:
        now = self._clock.now()
        for state, pending in list(self._pending.items()):
            if now >= pending.expires_at:
                del self._pending[state]


__all__ = [
    "SpotifyAuthManager",
    "SpotifyTokenManager",
    "create_pkce_challenge",
    "create_pkce_verifier",
]
