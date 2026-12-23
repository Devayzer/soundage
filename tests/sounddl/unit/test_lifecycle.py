"""Initialization, host lifecycle registration and shutdown tests."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from pathlib import Path

import pytest

from modules.sounddl import RuntimeState, create_runtime, register
from modules.sounddl.config.provider_settings import (
    DirectProviderSettings,
    ProviderSettings,
    SpotifyProviderSettings,
)
from modules.sounddl.config.settings import SoundDLSettings
from modules.sounddl.core.errors import (
    InvalidLifecycleTransitionError,
    ModuleDisabledError,
)
from tests.sounddl.support.host import HostHarness


def _inactive_providers() -> ProviderSettings:
    return ProviderSettings(
        spotify=SpotifyProviderSettings(enabled=False),
        direct=DirectProviderSettings(enabled=False),
    )


def _write(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_create_runtime_initializes_core_state(host: HostHarness) -> None:
    runtime = create_runtime(host.services, provider_settings=_inactive_providers())

    assert runtime.state is RuntimeState.CREATED
    assert runtime.is_running is False
    assert runtime.started_at is None
    assert runtime.stopped_at is None
    assert isinstance(runtime.settings, SoundDLSettings)
    assert runtime.provider_settings.spotify.enabled is False
    assert runtime.providers.ids() == ()
    assert len(runtime.providers) == 0
    assert host.logging.requested_names == ["sounddl.runtime"]
    assert host.lifecycle.startup_hooks == []
    assert host.lifecycle.shutdown_hooks == []


def test_register_wires_runtime_to_host_lifecycle(
    host: HostHarness, tmp_path: Path
) -> None:
    config = _write(tmp_path, "sounddl.ini", "[main]\nenabled = true\n")
    providers = _write(
        tmp_path,
        "sounddl.providers.ini",
        "[spotify]\nenabled = false\n[direct]\nenabled = false\n",
    )

    runtime = register(
        host.services,
        config_path=config,
        providers_config_path=providers,
    )

    assert runtime.state is RuntimeState.CREATED
    assert len(host.lifecycle.startup_hooks) == 1
    assert len(host.lifecycle.shutdown_hooks) == 1
    assert host.lifecycle.startup_hooks[0] == runtime.start
    assert host.lifecycle.shutdown_hooks[0] == runtime.stop


async def test_host_lifecycle_starts_and_stops_runtime(
    host: HostHarness, tmp_path: Path
) -> None:
    config = _write(tmp_path, "sounddl.ini", "[main]\nenabled = true\n")
    providers = _write(
        tmp_path,
        "sounddl.providers.ini",
        "[spotify]\nenabled = false\n[direct]\nenabled = false\n",
    )
    runtime = register(
        host.services,
        config_path=config,
        providers_config_path=providers,
    )

    await host.lifecycle.run_startup()

    state_before_shutdown = runtime.state
    assert state_before_shutdown is RuntimeState.RUNNING
    assert runtime.is_running
    assert runtime.started_at == host.clock.now()
    assert "SoundDL runtime started" in host.logging.messages

    host.clock.advance(5)
    await host.lifecycle.run_shutdown()

    assert runtime.state is RuntimeState.STOPPED
    assert runtime.is_running is False
    assert runtime.stopped_at == host.clock.now()
    assert runtime.stopped_at != runtime.started_at
    assert "SoundDL runtime stopped" in host.logging.messages


async def test_register_disabled_module_does_not_register_hooks(
    host: HostHarness, tmp_path: Path
) -> None:
    config = _write(tmp_path, "sounddl.ini", "[main]\nenabled = false\n")
    providers = _write(
        tmp_path,
        "sounddl.providers.ini",
        "[spotify]\nenabled = false\n[direct]\nenabled = false\n",
    )

    runtime = register(
        host.services,
        config_path=config,
        providers_config_path=providers,
    )

    assert runtime.state is RuntimeState.CREATED
    assert host.lifecycle.startup_hooks == []
    assert host.lifecycle.shutdown_hooks == []
    with pytest.raises(ModuleDisabledError) as caught:
        await runtime.start()
    assert caught.value.code == "module_disabled"
    assert runtime.state is RuntimeState.CREATED


async def test_start_twice_is_rejected(host: HostHarness) -> None:
    runtime = create_runtime(host.services, provider_settings=_inactive_providers())
    await runtime.start()

    with pytest.raises(InvalidLifecycleTransitionError) as caught:
        await runtime.start()

    assert caught.value.details == {"action": "start", "state": "running"}
    assert runtime.state is RuntimeState.RUNNING


async def test_stop_without_start_is_rejected(host: HostHarness) -> None:
    runtime = create_runtime(host.services, provider_settings=_inactive_providers())

    with pytest.raises(InvalidLifecycleTransitionError) as caught:
        await runtime.stop()

    assert caught.value.details == {"action": "stop", "state": "created"}
    assert runtime.state is RuntimeState.CREATED


async def test_stop_is_idempotent_and_records_time(host: HostHarness) -> None:
    runtime = create_runtime(host.services, provider_settings=_inactive_providers())
    await runtime.start()
    started_at = host.clock.now()
    host.clock.advance(30)

    await runtime.stop()
    stopped_at = runtime.stopped_at

    assert runtime.state is RuntimeState.STOPPED
    assert runtime.started_at == started_at
    assert stopped_at == started_at + timedelta(seconds=30)
    assert stopped_at is not None
    await runtime.stop()
    assert runtime.state is RuntimeState.STOPPED
    assert runtime.stopped_at is stopped_at
    assert host.logging.messages.count("SoundDL runtime stopped") == 1


async def test_start_after_stop_is_rejected(host: HostHarness) -> None:
    runtime = create_runtime(host.services, provider_settings=_inactive_providers())
    await runtime.start()
    await runtime.stop()

    with pytest.raises(InvalidLifecycleTransitionError) as caught:
        await runtime.start()

    assert caught.value.details == {"action": "start", "state": "stopped"}
    assert runtime.state is RuntimeState.STOPPED


async def test_start_does_not_create_background_tasks(host: HostHarness) -> None:
    runtime = create_runtime(host.services, provider_settings=_inactive_providers())
    before = len(asyncio.all_tasks())

    await runtime.start()
    after_start = len(asyncio.all_tasks())
    await runtime.stop()
    after_stop = len(asyncio.all_tasks())

    assert after_start == before
    assert after_stop == before


def test_missing_provider_credentials_produce_warning(host: HostHarness) -> None:
    create_runtime(host.services)

    assert any(
        "Provider 'spotify' is enabled but lacks required configuration: "
        "client_id, client_secret" in message
        for message in host.logging.messages
    )
