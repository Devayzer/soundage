"""Spotify metadata resolvers for tracks, albums, artists and playlists."""

from .albums import SpotifyAlbumResolver
from .artists import SpotifyArtistResolver
from .playlists import SpotifyPlaylistResolver
from .tracks import SpotifyTrackResolver

__all__ = [
    "SpotifyAlbumResolver",
    "SpotifyArtistResolver",
    "SpotifyPlaylistResolver",
    "SpotifyTrackResolver",
]
