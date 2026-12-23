"""Duck-typed provider adapters used only to test capability contracts."""

from __future__ import annotations

from collections.abc import Sequence
from typing import NoReturn

from modules.sounddl.providers.contracts import DownloadStream
from modules.sounddl.providers.models import (
    Capability,
    DownloadPlan,
    DownloadValidators,
    ProviderCandidate,
    ProviderContext,
    ProviderDescriptor,
    ProviderMetadata,
    ProviderReference,
    SearchRequest,
    SelectionSnapshot,
)


def make_descriptor(
    provider_id: str,
    capabilities: set[Capability] | frozenset[Capability],
    *,
    requires_credentials: bool = False,
    display_name: str | None = None,
) -> ProviderDescriptor:
    return ProviderDescriptor(
        id=provider_id,
        display_name=display_name or provider_id.title(),
        capabilities=frozenset(capabilities),
        config_section=provider_id,
        requires_credentials=requires_credentials,
    )


def _unexpected_call() -> NoReturn:
    raise AssertionError("test double method must not be called")


class SearchOnlyProvider:
    async def search(
        self,
        request: SearchRequest,
        context: ProviderContext,
    ) -> Sequence[ProviderCandidate]:
        _unexpected_call()


class MetadataOnlyProvider:
    async def fetch(
        self,
        reference: ProviderReference,
        context: ProviderContext,
    ) -> ProviderMetadata:
        return ProviderMetadata(provider_id="metadata-only", reference=reference)


class DownloadOnlyProvider:
    async def prepare(
        self,
        selection: SelectionSnapshot,
        context: ProviderContext,
    ) -> DownloadPlan:
        _unexpected_call()

    async def open(
        self,
        plan: DownloadPlan,
        byte_offset: int,
        validators: DownloadValidators | None,
        context: ProviderContext,
    ) -> DownloadStream:
        _unexpected_call()


class SearchAndMetadataProvider(SearchOnlyProvider):
    async def fetch(
        self,
        reference: ProviderReference,
        context: ProviderContext,
    ) -> ProviderMetadata:
        return ProviderMetadata(provider_id="search-and-metadata", reference=reference)


class AllCapabilitiesProvider(SearchAndMetadataProvider, DownloadOnlyProvider):
    """Test double implementing all three capability protocols."""
