"""Small in-memory TTL + LRU cache for Spotify metadata responses."""

from __future__ import annotations

import hashlib
import json
import threading
from collections import OrderedDict
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta

from ..core.clock import Clock


def make_spotify_cache_key(
    *,
    credential_scope: str,
    method: str,
    url: str,
    params: Mapping[str, object] | None = None,
) -> str:
    """Build a collision-resistant key without including credential values."""
    normalized = {
        "scope": credential_scope,
        "method": method.upper(),
        "url": url,
        "params": sorted((str(key), str(value)) for key, value in (params or {}).items()),
    }
    encoded = json.dumps(normalized, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


@dataclass(slots=True)
class _CacheEntry:
    value: object
    expires_at: datetime


class SpotifyCache:
    """TTL/LRU cache. ``ttl_seconds=0`` disables caching entirely."""

    __slots__ = ("_entries", "_lock", "_max_entries", "_ttl_seconds", "_clock")

    def __init__(
        self,
        *,
        ttl_seconds: int,
        max_entries: int,
        clock: Clock,
    ) -> None:
        if ttl_seconds < 0:
            raise ValueError("ttl_seconds must be non-negative")
        if max_entries < 1:
            raise ValueError("max_entries must be at least 1")
        self._ttl_seconds = ttl_seconds
        self._max_entries = max_entries
        self._clock = clock
        self._entries: OrderedDict[str, _CacheEntry] = OrderedDict()
        self._lock = threading.RLock()

    def get(self, key: str) -> object | None:
        if self._ttl_seconds == 0:
            return None
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                return None
            if self._clock.now() >= entry.expires_at:
                del self._entries[key]
                return None
            self._entries.move_to_end(key)
            return entry.value

    def set(self, key: str, value: object) -> None:
        if self._ttl_seconds == 0:
            return
        expires_at = self._clock.now() + timedelta(seconds=self._ttl_seconds)
        with self._lock:
            self._entries.pop(key, None)
            self._entries[key] = _CacheEntry(value=value, expires_at=expires_at)
            while len(self._entries) > self._max_entries:
                self._entries.popitem(last=False)

    def delete(self, key: str) -> None:
        with self._lock:
            self._entries.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._entries)
