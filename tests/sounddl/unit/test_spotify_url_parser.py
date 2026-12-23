"""Spotify URL/URI parser tests."""

from __future__ import annotations

import pytest

from modules.sounddl.spotify.errors import SpotifyInvalidReferenceError
from modules.sounddl.spotify.url_parser import SpotifyURLParser, validate_spotify_id
from tests.sounddl.support.spotify import ALBUM_ID, ARTIST_ID, PLAYLIST_ID, TRACK_ID


@pytest.mark.parametrize(
    ("value", "kind", "expected_id"),
    [
        (f"https://open.spotify.com/track/{TRACK_ID}", "track", TRACK_ID),
        (f"https://open.spotify.com/intl-de/album/{ALBUM_ID}?si=abc", "album", ALBUM_ID),
        (f"https://open.spotify.com/artist/{ARTIST_ID}/", "artist", ARTIST_ID),
        (f"https://open.spotify.com/playlist/{PLAYLIST_ID}?si=x&nd=1", "playlist", PLAYLIST_ID),
        (f"  https://open.spotify.com/track/{TRACK_ID}  ", "track", TRACK_ID),
        (f"spotify:track:{TRACK_ID}", "track", TRACK_ID),
        (f"spotify:album:{ALBUM_ID}", "album", ALBUM_ID),
        (f"spotify:artist:{ARTIST_ID}", "artist", ARTIST_ID),
        (f"spotify:playlist:{PLAYLIST_ID}", "playlist", PLAYLIST_ID),
    ],
)
def test_parse_supported_urls_and_uris(value: str, kind: str, expected_id: str) -> None:
    reference = SpotifyURLParser().parse(value)

    assert reference.kind == kind
    assert reference.external_id == expected_id


def test_parse_raw_id_requires_explicit_type() -> None:
    parser = SpotifyURLParser()

    with pytest.raises(SpotifyInvalidReferenceError):
        parser.parse(TRACK_ID)

    assert parser.parse(TRACK_ID, expected_type="track").external_id == TRACK_ID
    assert parser.parse(TRACK_ID, expected_type="ARTIST").kind == "artist"


def test_expected_type_mismatch_is_rejected() -> None:
    parser = SpotifyURLParser()

    with pytest.raises(SpotifyInvalidReferenceError):
        parser.parse(f"https://open.spotify.com/album/{ALBUM_ID}", expected_type="track")
    with pytest.raises(SpotifyInvalidReferenceError):
        parser.parse(TRACK_ID, expected_type="episode")


@pytest.mark.parametrize(
    "value",
    [
        "",
        "   ",
        "not a spotify reference",
        TRACK_ID[:-1],
        TRACK_ID + "A",
        "!" * 22,
        f"http://open.spotify.com/track/{TRACK_ID}",
        f"https://open.spotify.com.evil.test/track/{TRACK_ID}",
        f"https://evil.test/open.spotify.com/track/{TRACK_ID}",
        f"https://user@open.spotify.com/track/{TRACK_ID}",
        f"https://open.spotify.com:8443/track/{TRACK_ID}",
        f"https://open.spotify.com/embed/track/{TRACK_ID}",
        f"https://open.spotify.com/show/{TRACK_ID}",
        f"https://open.spotify.com/track/{TRACK_ID}/extra",
        "spotify:show:4uLU6hMCjMI75M1A2tKUQC",
        "spotify:track:short",
        "spotify:track",
        "file:///etc/passwd",
    ],
)
def test_invalid_or_unsafe_references_are_rejected(value: str) -> None:
    with pytest.raises(SpotifyInvalidReferenceError):
        SpotifyURLParser().parse(value)


def test_validate_spotify_id_trims_but_requires_exact_shape() -> None:
    assert validate_spotify_id(f"  {TRACK_ID}\n") == TRACK_ID
    with pytest.raises(SpotifyInvalidReferenceError):
        validate_spotify_id("abc")


def test_parser_does_not_accept_other_schemes_or_non_strings() -> None:
    parser = SpotifyURLParser()

    with pytest.raises(SpotifyInvalidReferenceError):
        parser.parse(123)  # type: ignore[arg-type]
    with pytest.raises(SpotifyInvalidReferenceError):
        parser.parse(f"ftp://open.spotify.com/track/{TRACK_ID}")
