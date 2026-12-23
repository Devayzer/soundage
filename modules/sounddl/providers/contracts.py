"""Independent provider capabilities.

Providers implement only the protocols for capabilities they actually
support. For example, a metadata-only provider never has to define download
methods, and Spotify is not expected to implement :class:`DownloadProvider`.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from typing import Protocol, runtime_checkable

from .models import (
    Capability,
    DownloadPlan,
    DownloadValidators,
    ProviderCandidate,
    ProviderContext,
    ProviderMetadata,
    ProviderReference,
    SearchRequest,
    SelectionSnapshot,
)


@runtime_checkable
class SearchProvider(Protocol):
    """A source that can search for audio candidates."""

    async def search(
        self,
        request: SearchRequest,
        context: ProviderContext,
    ) -> Sequence[ProviderCandidate]:
        """Return candidates for the request; errors are typed provider errors."""
        ...


@runtime_checkable
class MetadataProvider(Protocol):
    """A source that returns normalized metadata for a provider reference."""

    async def fetch(
        self,
        reference: ProviderReference,
        context: ProviderContext,
    ) -> ProviderMetadata:
        """Fetch metadata without downloading audio."""
        ...


class DownloadStream(Protocol):
    """An async byte stream with HTTP-like metadata for Download Engine."""

    @property
    def content_length(self) -> int | None: ...

    @property
    def content_type(self) -> str | None: ...

    @property
    def etag(self) -> str | None: ...

    @property
    def last_modified(self) -> str | None: ...

    @property
    def range_supported(self) -> bool | None: ...

    @property
    def final_url(self) -> str | None: ...

    def __aiter__(self) -> AsyncIterator[bytes]: ...

    async def aclose(self) -> None: ...


@runtime_checkable
class DownloadProvider(Protocol):
    """A source that can provide an authorized download stream."""

    async def prepare(
        self,
        selection: SelectionSnapshot,
        context: ProviderContext,
    ) -> DownloadPlan:
        """Resolve a selection to a concrete, policy-checked download plan."""
        ...

    async def open(
        self,
        plan: DownloadPlan,
        byte_offset: int,
        validators: DownloadValidators | None,
        context: ProviderContext,
    ) -> DownloadStream:
        """Open a stream at ``byte_offset``, optionally using validators."""
        ...


__all__ = [
    "Capability",
    "DownloadProvider",
    "DownloadStream",
    "MetadataProvider",
    "SearchProvider",
]
