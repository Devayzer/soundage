"""Provider capability contracts and the in-memory provider registry."""

from .contracts import DownloadProvider, DownloadStream, MetadataProvider, SearchProvider
from .models import (
    Availability,
    Capability,
    ProviderCandidate,
    ProviderContext,
    ProviderDescriptor,
    ProviderHealth,
    ProviderHealthStatus,
    ProviderMetadata,
    ProviderReference,
    SearchRequest,
)
from .registry import ProviderRegistry, RegisteredProvider

__all__ = [
    "Availability",
    "Capability",
    "DownloadProvider",
    "DownloadStream",
    "MetadataProvider",
    "ProviderCandidate",
    "ProviderContext",
    "ProviderDescriptor",
    "ProviderHealth",
    "ProviderHealthStatus",
    "ProviderMetadata",
    "ProviderReference",
    "ProviderRegistry",
    "RegisteredProvider",
    "SearchProvider",
    "SearchRequest",
]
