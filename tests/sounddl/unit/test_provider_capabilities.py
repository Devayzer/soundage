"""Provider capability contracts and provider DTO validation tests."""

from __future__ import annotations

import pytest
from pydantic import SecretStr, ValidationError

from modules.sounddl.providers.contracts import (
    DownloadProvider,
    MetadataProvider,
    SearchProvider,
)
from modules.sounddl.providers.models import (
    AlbumReference,
    Availability,
    Capability,
    DownloadPlan,
    ProviderCandidate,
    ProviderContext,
    ProviderDescriptor,
    ProviderReference,
    SearchRequest,
    TrackMetadata,
)
from tests.sounddl.support.providers import (
    AllCapabilitiesProvider,
    DownloadOnlyProvider,
    MetadataOnlyProvider,
    SearchAndMetadataProvider,
    SearchOnlyProvider,
    make_descriptor,
)


def test_capability_values_are_stable() -> None:
    assert [capability.value for capability in Capability] == [
        "search",
        "metadata",
        "download",
    ]
    assert set(Capability) == {
        Capability.SEARCH,
        Capability.METADATA,
        Capability.DOWNLOAD,
    }


def test_capability_protocols_are_independent() -> None:
    search = SearchOnlyProvider()
    metadata = MetadataOnlyProvider()
    download = DownloadOnlyProvider()
    both = SearchAndMetadataProvider()
    everything = AllCapabilitiesProvider()

    assert isinstance(search, SearchProvider)
    assert not isinstance(search, MetadataProvider)
    assert not isinstance(search, DownloadProvider)

    assert isinstance(metadata, MetadataProvider)
    assert not isinstance(metadata, SearchProvider)
    assert not isinstance(metadata, DownloadProvider)

    assert isinstance(download, DownloadProvider)
    assert not isinstance(download, SearchProvider)
    assert not isinstance(download, MetadataProvider)

    assert isinstance(both, SearchProvider)
    assert isinstance(both, MetadataProvider)
    assert not isinstance(both, DownloadProvider)

    assert isinstance(everything, SearchProvider)
    assert isinstance(everything, MetadataProvider)
    assert isinstance(everything, DownloadProvider)


def test_metadata_only_provider_never_declares_or_exposes_download() -> None:
    """Representative metadata-only provider (Spotify shape) has no download API."""
    ProviderDescriptor.model_validate(
        {
            "id": "spotify-like",
            "display_name": "Spotify-like metadata source",
            "capabilities": {"metadata"},
            "config_section": "spotify-like",
        }
    )
    provider = MetadataOnlyProvider()

    assert isinstance(provider, MetadataProvider)
    assert not hasattr(provider, "prepare")
    assert not hasattr(provider, "open")
    assert not isinstance(provider, DownloadProvider)


def test_descriptor_requires_at_least_one_valid_capability() -> None:
    with pytest.raises(ValidationError):
        ProviderDescriptor(
            id="empty",
            display_name="Empty",
            capabilities=frozenset(),
            config_section="empty",
        )
    with pytest.raises(ValidationError):
        make_descriptor("Provider", {Capability.SEARCH})
    descriptor = make_descriptor("valid-id", {Capability.SEARCH}, requires_credentials=True)
    assert descriptor.capabilities == frozenset({Capability.SEARCH})
    assert descriptor.requires_credentials is True
    with pytest.raises(ValidationError):
        descriptor.display_name = "Changed"


async def test_metadata_contract_roundtrip() -> None:
    provider = MetadataOnlyProvider()
    reference = ProviderReference(kind="track", external_id="spotify-track-id")
    result = await provider.fetch(reference, ProviderContext(request_id="req-1"))

    assert result.provider_id == "metadata-only"
    assert result.reference == reference
    assert result.track is None


def test_basic_provider_models_validate() -> None:
    track = TrackMetadata(
        source="spotify",
        source_track_id="track-id",
        title="Track title",
        album=AlbumReference(name="Album"),
        duration_ms=120000,
        isrc="USABC1234567",
    )
    candidate = ProviderCandidate(
        provider_id="search-only",
        external_id="candidate-id",
        title=track.title,
        duration_ms=track.duration_ms,
        availability=Availability.UNKNOWN,
        metadata={"format": "flac"},
    )
    plan = DownloadPlan(
        provider_id="download-only",
        url=SecretStr("https://example.test/audio.flac?token=secret"),
    )

    assert candidate.title == "Track title"
    assert track.album is not None and track.album.name == "Album"
    assert "secret" not in repr(plan)
    assert "secret" not in str(plan)
    with pytest.raises(ValidationError):
        ProviderCandidate(
            provider_id="p",
            external_id="x",
            title="t",
            availability="somewhere",  # type: ignore[arg-type]
        )
    with pytest.raises(ValidationError):
        SearchRequest()
    with pytest.raises(ValidationError):
        TrackMetadata(source="spotify", source_track_id="id", title="title", duration_ms=-1)


def test_search_request_accepts_title_or_query_variants() -> None:
    assert SearchRequest(title="Track").title == "Track"
    assert SearchRequest(query_variants=("track artist",)).query_variants == ("track artist",)
    with pytest.raises(ValidationError):
        SearchRequest(limit=51)
