"""Strict parser for official Spotify track/album/artist/playlist references."""

from __future__ import annotations

import re
from typing import Literal, cast
from urllib.parse import urlsplit

from ..providers.models import ProviderReference
from .errors import SpotifyInvalidReferenceError

SpotifyKind = Literal["track", "album", "artist", "playlist"]
_ALLOWED_KINDS: frozenset[str] = frozenset({"track", "album", "artist", "playlist"})
_ID_RE = re.compile(r"^[A-Za-z0-9]{22}$")
_LOCALE_RE = re.compile(r"^intl-[a-z]{2}(?:-[a-z]{2})?$")
_OFFICIAL_HOST = "open.spotify.com"


def validate_spotify_id(value: str) -> str:
    """Return a valid 22-character base62 Spotify ID or raise."""
    text = value.strip()
    if not _ID_RE.fullmatch(text):
        raise SpotifyInvalidReferenceError(
            "Spotify ID must be 22 base62 characters",
        )
    return text


def _validate_kind(value: str) -> SpotifyKind:
    kind = value.strip().casefold()
    if kind not in _ALLOWED_KINDS:
        raise SpotifyInvalidReferenceError(
            "Unsupported Spotify resource type; expected track, album, artist or playlist"
        )
    return cast(SpotifyKind, kind)


class SpotifyURLParser:
    """Parses Spotify URLs, URIs and explicit IDs without performing any IO.

    Accepted forms:

    * ``https://open.spotify.com/{track|album|artist|playlist}/{id}``
      (optionally with an ``/intl-xx/`` prefix and query string);
    * ``spotify:{track|album|artist|playlist}:{id}``;
    * a raw 22-character ID only when ``expected_type`` is supplied.

    Arbitrary hosts, HTTP URLs, other schemes and malformed IDs are rejected.
    """

    def parse(
        self,
        value: str,
        *,
        expected_type: str | None = None,
    ) -> ProviderReference:
        if not isinstance(value, str):
            raise SpotifyInvalidReferenceError("Spotify reference must be a string")
        text = value.strip()
        if not text:
            raise SpotifyInvalidReferenceError("Spotify reference must not be empty")
        expected = _validate_kind(expected_type) if expected_type is not None else None
        if text.casefold().startswith("spotify:"):
            reference = self._parse_uri(text)
        elif "://" in text:
            reference = self._parse_url(text)
        else:
            if expected is None:
                raise SpotifyInvalidReferenceError(
                    "A raw Spotify ID requires an explicit resource type"
                )
            reference = ProviderReference(kind=expected, external_id=validate_spotify_id(text))
        if expected is not None and reference.kind != expected:
            raise SpotifyInvalidReferenceError(
                "Spotify reference type does not match the requested type"
            )
        return reference

    def _parse_uri(self, text: str) -> ProviderReference:
        parts = text.split(":")
        if len(parts) != 3 or parts[0].casefold() != "spotify":
            raise SpotifyInvalidReferenceError("Invalid Spotify URI")
        kind = _validate_kind(parts[1])
        return ProviderReference(kind=kind, external_id=validate_spotify_id(parts[2]))

    def _parse_url(self, text: str) -> ProviderReference:
        try:
            parsed = urlsplit(text)
            port = parsed.port
        except ValueError as exc:
            raise SpotifyInvalidReferenceError("Invalid Spotify URL") from exc
        if (
            parsed.scheme.casefold() != "https"
            or (parsed.hostname or "").casefold() != _OFFICIAL_HOST
            or parsed.username is not None
            or parsed.password is not None
            or port not in (None, 443)
        ):
            raise SpotifyInvalidReferenceError("Only official open.spotify.com URLs are allowed")
        segments = [segment for segment in parsed.path.split("/") if segment]
        if segments and _LOCALE_RE.fullmatch(segments[0].casefold()):
            segments = segments[1:]
        if len(segments) != 2:
            raise SpotifyInvalidReferenceError(
                "Spotify URL must identify a track, album, artist or playlist"
            )
        kind = _validate_kind(segments[0])
        return ProviderReference(kind=kind, external_id=validate_spotify_id(segments[1]))
