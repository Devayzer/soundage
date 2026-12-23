"""Host-owned secret storage contract used for OAuth tokens.

The host implementation is responsible for encryption at rest and access
control. SoundDL only passes opaque string payloads and never logs them.

The real Soundage host is not present in this repository yet; production
implementations belong to the host. Tests use an in-memory fake.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class SecretStore(Protocol):
    """Minimal async key/value secret store."""

    async def get(self, key: str) -> str | None:
        """Return the stored secret value or ``None`` when the key is absent."""
        ...

    async def set(self, key: str, value: str) -> None:
        """Store or replace the secret value for ``key``."""
        ...

    async def delete(self, key: str) -> None:
        """Delete the key if it exists."""
        ...
