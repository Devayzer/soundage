"""Composition root for the foundation phase.

The real Soundage host was absent from the repository when this module was
implemented. ``register`` wires only the ports that exist in the Host
Integration Contract at this point: lifecycle callbacks, logger factory and
clock. It creates no HTTP server, database engine or background task.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING

from .config.loader import load_provider_settings, load_settings
from .config.provider_settings import ProviderSettings
from .config.settings import SoundDLSettings
from .core.clock import Clock, SystemClock
from .core.host import HostServices
from .core.logging import SoundDLLoggerFactory
from .providers.registry import ProviderRegistry
from .runtime import SoundDLRuntime

if TYPE_CHECKING:
    from .spotify.provider import SpotifyMetadataProvider


def create_runtime(
    host: HostServices,
    *,
    settings: SoundDLSettings | None = None,
    provider_settings: ProviderSettings | None = None,
) -> SoundDLRuntime:
    """Build a runtime from already validated settings without mounting it."""
    resolved_settings = settings if settings is not None else SoundDLSettings()
    resolved_provider_settings = (
        provider_settings if provider_settings is not None else ProviderSettings()
    )
    clock: Clock = host.clock if host.clock is not None else SystemClock()
    logger_factory = SoundDLLoggerFactory(host.logger_factory)
    logger = logger_factory.get_logger("runtime")
    registry = ProviderRegistry()
    runtime = SoundDLRuntime(
        settings=resolved_settings,
        provider_settings=resolved_provider_settings,
        registry=registry,
        logger=logger,
        clock=clock,
    )
    if resolved_settings.main.enabled:
        for provider_id, missing in resolved_provider_settings.configuration_problems().items():
            logger.warning(
                "Provider %r is enabled but lacks required configuration: %s",
                provider_id,
                ", ".join(missing),
            )
    return runtime


def register(
    host: HostServices,
    *,
    config_path: str | os.PathLike[str] | None = None,
    providers_config_path: str | os.PathLike[str] | None = None,
) -> SoundDLRuntime:
    """Load configuration, create a runtime and register its lifecycle hooks.

    If ``main.enabled`` is false, no hooks are registered and no runtime is
    started. The caller may still inspect the returned, unstarted runtime.
    """
    settings = load_settings(config_path)
    provider_settings = load_provider_settings(providers_config_path)
    runtime = create_runtime(
        host,
        settings=settings,
        provider_settings=provider_settings,
    )
    spotify_provider: SpotifyMetadataProvider | None = None
    if settings.main.enabled:
        spotify_provider = attach_spotify_provider(runtime, host)
    if settings.main.enabled:
        host.lifecycle.on_startup(runtime.start)
        host.lifecycle.on_shutdown(runtime.stop)
        if spotify_provider is not None:
            host.lifecycle.on_shutdown(spotify_provider.aclose)
        runtime.logger.info("SoundDL lifecycle registered with host")
    else:
        runtime.logger.info(
            "SoundDL is disabled by configuration; lifecycle hooks were not registered"
        )
    return runtime


def attach_spotify_provider(
    runtime: SoundDLRuntime,
    host: HostServices,
) -> SpotifyMetadataProvider | None:
    """Build and register Spotify metadata when it is enabled and configured.

    No provider is registered while required credentials are missing. The
    returned provider, if any, owns its HTTP clients; ``bootstrap.register``
    attaches ``aclose`` as a host shutdown hook. Direct callers are responsible
    for closing it.
    """
    spotify_settings = runtime.provider_settings.spotify
    if not spotify_settings.enabled or spotify_settings.missing_required_credentials:
        return None
    if spotify_settings.user_authentication and host.secret_store is None:
        runtime.logger.warning(
            "Spotify user authorization is enabled but the host provides no secret store; "
            "PKCE token exchange will fail until a SecretStore is available"
        )
    from .core.clock import SystemClock
    from .spotify.provider import create_spotify_metadata_provider

    provider = create_spotify_metadata_provider(
        spotify_settings,
        clock=host.clock if host.clock is not None else SystemClock(),
        logger=runtime.logger,
        secret_store=host.secret_store,
    )
    provider.register(runtime.providers)
    runtime.logger.info("Spotify metadata provider registered")
    return provider


__all__ = ["attach_spotify_provider", "create_runtime", "register"]
