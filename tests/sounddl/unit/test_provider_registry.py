"""Provider registration, removal, capability enforcement and fingerprint tests."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest

from modules.sounddl.core.errors import (
    InvalidProviderError,
    ProviderAlreadyRegisteredError,
    ProviderCapabilityError,
    ProviderNotFoundError,
)
from modules.sounddl.providers.models import Capability
from modules.sounddl.providers.registry import ProviderRegistry
from tests.sounddl.support.providers import (
    DownloadOnlyProvider,
    MetadataOnlyProvider,
    SearchAndMetadataProvider,
    SearchOnlyProvider,
    make_descriptor,
)


def test_register_get_list_and_unregister() -> None:
    registry = ProviderRegistry()
    descriptor = make_descriptor("search-a", {Capability.SEARCH})
    provider = SearchOnlyProvider()

    registry.register(descriptor, provider)

    assert len(registry) == 1
    assert "search-a" in registry
    assert registry.ids() == ("search-a",)
    registration = registry.require("search-a")
    assert registration.descriptor == descriptor
    assert registration.provider is provider
    assert registry.get("search-a") is registration
    assert registry.get("missing") is None
    assert registry.list_providers() == (registration,)
    assert registry.list_providers(Capability.SEARCH) == (registration,)
    assert registry.list_providers(Capability.DOWNLOAD) == ()

    removed = registry.unregister("search-a")

    assert removed is registration
    assert len(registry) == 0
    assert "search-a" not in registry
    assert registry.ids() == ()
    assert registry.get("search-a") is None
    with pytest.raises(ProviderNotFoundError):
        registry.require("search-a")
    with pytest.raises(ProviderNotFoundError):
        registry.unregister("search-a")


def test_duplicate_provider_id_is_rejected() -> None:
    registry = ProviderRegistry()
    original = SearchOnlyProvider()
    registry.register(make_descriptor("same-id", {Capability.SEARCH}), original)

    with pytest.raises(ProviderAlreadyRegisteredError) as caught:
        registry.register(make_descriptor("same-id", {Capability.METADATA}), MetadataOnlyProvider())

    assert caught.value.details == {"provider_id": "same-id"}
    assert registry.list_providers()[0].provider is original
    assert len(registry) == 1


@pytest.mark.parametrize(
    ("provider", "capabilities", "missing", "undeclared"),
    [
        (MetadataOnlyProvider(), {Capability.METADATA, Capability.DOWNLOAD}, ["download"], []),
        (SearchOnlyProvider(), {Capability.METADATA}, ["metadata"], ["search"]),
        (SearchAndMetadataProvider(), {Capability.SEARCH}, [], ["metadata"]),
        (DownloadOnlyProvider(), {Capability.SEARCH, Capability.DOWNLOAD}, ["search"], []),
    ],
)
def test_declared_capabilities_must_match_implemented_protocols(
    provider: object,
    capabilities: set[Capability],
    missing: list[str],
    undeclared: list[str],
) -> None:
    registry = ProviderRegistry()

    with pytest.raises(ProviderCapabilityError) as caught:
        registry.register(make_descriptor("mismatch", capabilities), provider)

    details = caught.value.details
    assert details["missing"] == missing
    assert details["undeclared"] == undeclared
    assert len(registry) == 0


def test_multi_capability_provider_registers_and_filters_by_capability() -> None:
    registry = ProviderRegistry()
    registry.register(make_descriptor("search-a", {Capability.SEARCH}), SearchOnlyProvider())
    registry.register(make_descriptor("meta-b", {Capability.METADATA}), MetadataOnlyProvider())
    registry.register(
        make_descriptor("both-c", {Capability.SEARCH, Capability.METADATA}),
        SearchAndMetadataProvider(),
    )

    assert registry.ids() == ("search-a", "meta-b", "both-c")
    assert [item.provider_id for item in registry.list_providers(Capability.SEARCH)] == [
        "search-a",
        "both-c",
    ]
    assert [item.provider_id for item in registry.list_providers(Capability.METADATA)] == [
        "meta-b",
        "both-c",
    ]
    assert [item.provider_id for item in registry.list_providers(Capability.DOWNLOAD)] == []
    assert [item.provider_id for item in registry.list_providers()] == [
        "search-a",
        "meta-b",
        "both-c",
    ]


def test_provider_must_be_an_instance_not_none_or_a_class() -> None:
    registry = ProviderRegistry()
    descriptor = make_descriptor("invalid", {Capability.SEARCH})

    with pytest.raises(InvalidProviderError):
        registry.register(descriptor, None)
    with pytest.raises(InvalidProviderError):
        registry.register(descriptor, SearchOnlyProvider)
    assert len(registry) == 0


def test_fingerprint_is_deterministic_and_changes_on_registry_change() -> None:
    first = ProviderRegistry()
    empty = first.fingerprint
    first.register(make_descriptor("search-a", {Capability.SEARCH}), SearchOnlyProvider())
    after_search = first.fingerprint
    first.register(make_descriptor("meta-b", {Capability.METADATA}), MetadataOnlyProvider())
    after_meta = first.fingerprint

    second = ProviderRegistry()
    second.register(make_descriptor("meta-b", {Capability.METADATA}), MetadataOnlyProvider())
    second.register(make_descriptor("search-a", {Capability.SEARCH}), SearchOnlyProvider())

    assert len(empty) == 64
    assert empty != after_search
    assert after_search != after_meta
    assert first.fingerprint == after_meta
    assert second.fingerprint == after_meta
    first.unregister("meta-b")
    assert first.fingerprint == after_search


def test_concurrent_registrations_do_not_lose_entries() -> None:
    registry = ProviderRegistry()

    def register(index: int) -> None:
        provider_id = f"provider-{index:02d}"
        registry.register(
            make_descriptor(provider_id, {Capability.SEARCH}),
            SearchOnlyProvider(),
        )

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(register, range(40)))

    assert len(registry) == 40
    assert len(set(registry.ids())) == 40
