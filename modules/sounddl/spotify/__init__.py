"""Spotify Metadata Engine for SoundDL.

Public API includes OAuth managers, the Web API client, URL parser, cache,
normalizer, resolvers and the existing ``MetadataProvider`` adapter.
"""

from .auth import (
    SpotifyAuthManager,
    SpotifyTokenManager,
    create_pkce_challenge,
    create_pkce_verifier,
)
from .cache import SpotifyCache
from .client import SpotifyClient
from .errors import (
    SpotifyAccessDeniedError,
    SpotifyAuthError,
    SpotifyAuthenticationRequiredError,
    SpotifyBadRequestError,
    SpotifyConfigurationError,
    SpotifyError,
    SpotifyInvalidClientError,
    SpotifyInvalidReferenceError,
    SpotifyInvalidRequestError,
    SpotifyInvalidResponseError,
    SpotifyNetworkError,
    SpotifyNotFoundError,
    SpotifyQuotaExceededError,
    SpotifyRateLimitedError,
    SpotifyReauthenticationRequiredError,
    SpotifyRequestError,
    SpotifyUnavailableError,
)
from .models import (
    SpotifyAlbum,
    SpotifyArtist,
    SpotifyAuthorizationRequest,
    SpotifyAuthorizationResult,
    SpotifyPlaylist,
    SpotifyProviderMetadata,
    SpotifySearchResults,
    SpotifySearchType,
    SpotifyTrack,
)
from .normalizer import SpotifyMetadataNormalizer
from .provider import (
    SpotifyMetadataProvider,
    create_spotify_metadata_provider,
)
from .rate_limit import SpotifyRateLimiter
from .resolvers import (
    SpotifyAlbumResolver,
    SpotifyArtistResolver,
    SpotifyPlaylistResolver,
    SpotifyTrackResolver,
)
from .url_parser import SpotifyURLParser

__all__ = [
    "SpotifyAccessDeniedError",
    "SpotifyAlbum",
    "SpotifyAlbumResolver",
    "SpotifyArtist",
    "SpotifyArtistResolver",
    "SpotifyAuthError",
    "SpotifyAuthManager",
    "SpotifyAuthenticationRequiredError",
    "SpotifyAuthorizationRequest",
    "SpotifyAuthorizationResult",
    "SpotifyBadRequestError",
    "SpotifyCache",
    "SpotifyClient",
    "SpotifyConfigurationError",
    "SpotifyError",
    "SpotifyInvalidClientError",
    "SpotifyInvalidReferenceError",
    "SpotifyInvalidRequestError",
    "SpotifyInvalidResponseError",
    "SpotifyMetadataNormalizer",
    "SpotifyMetadataProvider",
    "SpotifyNetworkError",
    "SpotifyNotFoundError",
    "SpotifyPlaylist",
    "SpotifyPlaylistResolver",
    "SpotifyProviderMetadata",
    "SpotifyQuotaExceededError",
    "SpotifyRateLimitedError",
    "SpotifyRateLimiter",
    "SpotifyReauthenticationRequiredError",
    "SpotifyRequestError",
    "SpotifySearchResults",
    "SpotifySearchType",
    "SpotifyTokenManager",
    "SpotifyTrack",
    "SpotifyTrackResolver",
    "SpotifyURLParser",
    "SpotifyUnavailableError",
    "create_pkce_challenge",
    "create_pkce_verifier",
    "create_spotify_metadata_provider",
]
