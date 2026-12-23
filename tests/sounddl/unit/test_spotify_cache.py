"""SpotifyCache TTL/LRU tests."""

from __future__ import annotations

from modules.sounddl.spotify.cache import SpotifyCache, make_spotify_cache_key
from tests.sounddl.support.host import FakeClock


def make_cache(*, ttl: int = 300, max_entries: int = 2, clock: FakeClock | None = None) -> SpotifyCache:
    return SpotifyCache(
        ttl_seconds=ttl,
        max_entries=max_entries,
        clock=clock if clock is not None else FakeClock(),
    )


def test_cache_returns_values_until_ttl_expires() -> None:
    clock = FakeClock()
    cache = make_cache(clock=clock)
    cache.set("key", {"value": 1})

    assert cache.get("key") == {"value": 1}
    clock.advance(299)
    assert cache.get("key") == {"value": 1}
    clock.advance(2)
    assert cache.get("key") is None
    assert len(cache) == 0


def test_cache_evicts_least_recently_used_entry() -> None:
    cache = make_cache(max_entries=2)
    cache.set("a", 1)
    cache.set("b", 2)
    assert cache.get("a") == 1
    cache.set("c", 3)

    assert cache.get("a") == 1
    assert cache.get("b") is None
    assert cache.get("c") == 3
    assert len(cache) == 2


def test_zero_ttl_disables_cache() -> None:
    cache = make_cache(ttl=0)
    cache.set("key", object())
    assert cache.get("key") is None
    assert len(cache) == 0


def test_delete_and_clear() -> None:
    cache = make_cache(max_entries=5)
    cache.set("a", 1)
    cache.set("b", 2)
    cache.delete("a")
    assert cache.get("a") is None
    assert cache.get("b") == 2
    cache.clear()
    assert len(cache) == 0


def test_cache_key_depends_on_scope_url_and_params_not_order() -> None:
    first = make_spotify_cache_key(
        credential_scope="app",
        method="GET",
        url="https://api.spotify.com/v1/tracks/x",
        params={"market": "US", "limit": "10"},
    )
    reordered = make_spotify_cache_key(
        credential_scope="app",
        method="GET",
        url="https://api.spotify.com/v1/tracks/x",
        params={"limit": "10", "market": "US"},
    )
    user_scoped = make_spotify_cache_key(
        credential_scope="user:abc",
        method="GET",
        url="https://api.spotify.com/v1/tracks/x",
        params={"market": "US", "limit": "10"},
    )
    other_url = make_spotify_cache_key(
        credential_scope="app",
        method="GET",
        url="https://api.spotify.com/v1/tracks/y",
        params={"market": "US", "limit": "10"},
    )

    assert first == reordered
    assert first != user_scoped
    assert first != other_url
    assert len(first) == 64
