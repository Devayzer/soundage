"""Thread-safe in-memory provider registry with capability enforcement."""

from __future__ import annotations

import hashlib
import json
import threading
from dataclasses import dataclass

from ..core.errors import (
    InvalidProviderError,
    ProviderAlreadyRegisteredError,
    ProviderCapabilityError,
    ProviderNotFoundError,
)
from .contracts import DownloadProvider, MetadataProvider, SearchProvider
from .models import Capability, ProviderDescriptor


@dataclass(frozen=True, slots=True)
class RegisteredProvider:
    """A registered descriptor paired with its adapter instance."""

    descriptor: ProviderDescriptor
    provider: object

    @property
    def provider_id(self) -> str:
        return self.descriptor.id


def _implements(provider: object, capability: Capability) -> bool:
    if capability is Capability.SEARCH:
        return isinstance(provider, SearchProvider)
    if capability is Capability.METADATA:
        return isinstance(provider, MetadataProvider)
    if capability is Capability.DOWNLOAD:
        return isinstance(provider, DownloadProvider)
    return False


class ProviderRegistry:
    """Stores providers by descriptor id and never owns provider lifecycle.

    Registration is synchronous and safe to call from startup code. Listing
    returns immutable tuples; the registry never calls provider methods.
    """

    __slots__ = ("_lock", "_providers")

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._providers: dict[str, RegisteredProvider] = {}

    def register(self, descriptor: ProviderDescriptor, provider: object) -> None:
        """Register ``provider`` after validating capabilities and uniqueness."""
        if not isinstance(descriptor, ProviderDescriptor):
            raise InvalidProviderError("descriptor must be a ProviderDescriptor")
        if provider is None or isinstance(provider, type):
            raise InvalidProviderError(
                f"Provider {descriptor.id!r} must be an adapter instance",
                details={"provider_id": descriptor.id},
            )
        actual = {
            capability
            for capability in Capability
            if _implements(provider, capability)
        }
        declared = set(descriptor.capabilities)
        if actual != declared:
            missing = sorted(capability.value for capability in declared - actual)
            undeclared = sorted(capability.value for capability in actual - declared)
            raise ProviderCapabilityError(
                f"Provider {descriptor.id!r} capabilities do not match "
                "its implemented interfaces",
                details={
                    "provider_id": descriptor.id,
                    "declared": sorted(capability.value for capability in declared),
                    "missing": missing,
                    "undeclared": undeclared,
                },
            )
        with self._lock:
            if descriptor.id in self._providers:
                raise ProviderAlreadyRegisteredError(
                    f"Provider {descriptor.id!r} is already registered",
                    details={"provider_id": descriptor.id},
                )
            self._providers[descriptor.id] = RegisteredProvider(
                descriptor=descriptor,
                provider=provider,
            )

    def unregister(self, provider_id: str) -> RegisteredProvider:
        """Remove and return a provider; raise ProviderNotFoundError if absent."""
        with self._lock:
            registration = self._providers.pop(provider_id, None)
        if registration is None:
            raise ProviderNotFoundError(
                f"Provider {provider_id!r} is not registered",
                details={"provider_id": provider_id},
            )
        return registration

    def get(self, provider_id: str) -> RegisteredProvider | None:
        with self._lock:
            return self._providers.get(provider_id)

    def require(self, provider_id: str) -> RegisteredProvider:
        registration = self.get(provider_id)
        if registration is None:
            raise ProviderNotFoundError(
                f"Provider {provider_id!r} is not registered",
                details={"provider_id": provider_id},
            )
        return registration

    def list_providers(
        self,
        capability: Capability | None = None,
    ) -> tuple[RegisteredProvider, ...]:
        with self._lock:
            registrations = tuple(self._providers.values())
        if capability is None:
            return registrations
        return tuple(
            item for item in registrations if capability in item.descriptor.capabilities
        )

    def ids(self) -> tuple[str, ...]:
        with self._lock:
            return tuple(self._providers)

    @property
    def fingerprint(self) -> str:
        """Stable hash of registered descriptors for future search cache keys."""
        with self._lock:
            registrations = tuple(self._providers.values())
        canonical = [
            {
                "id": item.descriptor.id,
                "display_name": item.descriptor.display_name,
                "capabilities": sorted(c.value for c in item.descriptor.capabilities),
                "config_section": item.descriptor.config_section,
                "requires_credentials": item.descriptor.requires_credentials,
                "contract_version": item.descriptor.contract_version,
            }
            for item in sorted(registrations, key=lambda entry: entry.descriptor.id)
        ]
        encoded = json.dumps(
            canonical,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()

    def __len__(self) -> int:
        with self._lock:
            return len(self._providers)

    def __contains__(self, provider_id: object) -> bool:
        if not isinstance(provider_id, str):
            return False
        with self._lock:
            return provider_id in self._providers
