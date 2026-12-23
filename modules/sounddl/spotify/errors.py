"""Typed errors raised by the Spotify metadata engine."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ..core.errors import SoundDLError


class SpotifyError(SoundDLError):
    """Base class for expected Spotify integration errors."""

    code = "spotify_error"


class SpotifyConfigurationError(SpotifyError):
    code = "spotify_configuration_error"


class SpotifyInvalidRequestError(SpotifyError):
    code = "spotify_invalid_request"


class SpotifyInvalidReferenceError(SpotifyError):
    code = "invalid_spotify_ref"


class SpotifyAuthError(SpotifyError):
    """OAuth flow or token endpoint failure."""

    code = "spotify_auth_error"


class SpotifyAuthStateError(SpotifyAuthError):
    code = "spotify_invalid_state"


class SpotifyReauthenticationRequiredError(SpotifyAuthError):
    """The user must authorize SoundDL again (missing, expired or revoked token)."""

    code = "spotify_reauthentication_required"


class SpotifyAuthenticationRequiredError(SpotifyAuthError):
    """No user token is available; start an authorization flow first."""

    code = "spotify_authentication_required"


class SpotifyInvalidClientError(SpotifyAuthError):
    """The token endpoint rejected the application's client credentials."""

    code = "spotify_invalid_client"


class SpotifyRequestError(SpotifyError):
    """An HTTP request to the Spotify Web API failed."""

    code = "spotify_request_failed"

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        retry_after: float | None = None,
        details: Mapping[str, Any] | None = None,
    ) -> None:
        merged = dict(details) if details is not None else {}
        if status_code is not None:
            merged.setdefault("status_code", status_code)
        if retry_after is not None:
            merged.setdefault("retry_after", retry_after)
        self.status_code = status_code
        self.retry_after = retry_after
        super().__init__(message, details=merged)


class SpotifyBadRequestError(SpotifyRequestError):
    code = "spotify_bad_request"


class SpotifyAuthenticationError(SpotifyRequestError):
    code = "spotify_authentication_error"


class SpotifyAccessDeniedError(SpotifyRequestError):
    code = "spotify_access_denied"


class SpotifyNotFoundError(SpotifyRequestError):
    code = "spotify_not_found"


class SpotifyRateLimitedError(SpotifyRequestError):
    code = "spotify_rate_limited"


class SpotifyQuotaExceededError(SpotifyRequestError):
    code = "spotify_quota_exceeded"


class SpotifyUnavailableError(SpotifyRequestError):
    code = "spotify_unavailable"


class SpotifyNetworkError(SpotifyRequestError):
    code = "spotify_network_error"


class SpotifyInvalidResponseError(SpotifyError):
    code = "spotify_invalid_response"
