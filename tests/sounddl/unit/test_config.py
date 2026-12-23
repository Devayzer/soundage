"""Configuration loading, defaults and validation tests."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from modules.sounddl.config.loader import load_provider_settings, load_settings
from modules.sounddl.config.settings import AudioFormat
from modules.sounddl.core.errors import (
    ConfigEnvironmentError,
    ConfigFileNotFoundError,
    ConfigParseError,
    ConfigValidationError,
)


def _write(tmp_path: Path, text: str, name: str = "sounddl.ini") -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_shipped_default_config_loads() -> None:
    settings = load_settings(environ={})

    assert settings.main.enabled is True
    assert settings.main.auto_import is True
    assert settings.main.audio_only is True
    assert settings.search.default_limit == 20
    assert settings.queue.max_concurrent == 10
    assert settings.download.quality == "original"
    assert settings.audio.validation_enabled is True
    assert settings.audio.transcode is False
    assert settings.audio.normalize is False
    assert settings.audio.allowed_formats == frozenset(AudioFormat)
    assert settings.storage.temporary_dir == "/data/sounddl/temp"
    assert settings.library.hash_algorithm == "sha256"
    assert settings.matching.weight_isrc == 40
    assert settings.matching.weight_title == 20
    assert settings.matching.weight_artist == 20
    assert settings.matching.weight_duration == 15
    assert settings.matching.weight_album == 5
    assert settings.effective_auto_import is True
    assert settings.model_dump(by_alias=True)["audio"]["validate"] is True


def test_shipped_provider_config_loads_without_real_credentials() -> None:
    providers = load_provider_settings(environ={})

    assert providers.enabled_provider_ids() == ("spotify", "direct")
    assert providers.configuration_problems() == {
        "spotify": ("client_id", "client_secret"),
    }
    assert providers.direct.enabled is True
    assert providers.youtube.enabled is False
    assert providers.soundcloud.enabled is False
    assert providers.spotify.max_concurrent_requests == 4


def test_partial_file_uses_defaults(tmp_path: Path) -> None:
    path = _write(tmp_path, "[search]\ndefault_limit = 7\n")

    settings = load_settings(path, environ={})

    assert settings.search.default_limit == 7
    assert settings.search.cache_ttl == 300
    assert settings.queue.max_concurrent == 10


def test_environment_placeholder_is_expanded(tmp_path: Path) -> None:
    path = _write(tmp_path, "[storage]\ntemporary_dir = ${SOUNDDL_TEST_TEMP}\n")

    settings = load_settings(path, environ={"SOUNDDL_TEST_TEMP": "/srv/sounddl/tmp"})

    assert settings.storage.temporary_dir == "/srv/sounddl/tmp"
    assert settings.effective_auto_import is True


def test_missing_environment_variable_is_reported(tmp_path: Path) -> None:
    path = _write(tmp_path, "[storage]\ntemporary_dir = ${MISSING_TEMP}\n")

    with pytest.raises(ConfigEnvironmentError) as caught:
        load_settings(path, environ={})

    error = caught.value
    assert error.code == "config_missing_environment_variable"
    assert error.details == {"variables": ["MISSING_TEMP"]}
    assert "MISSING_TEMP" in error.message


def test_explicit_missing_path_is_reported(tmp_path: Path) -> None:
    missing = tmp_path / "does-not-exist.ini"

    with pytest.raises(ConfigFileNotFoundError) as caught:
        load_settings(missing, environ={})

    assert caught.value.code == "config_file_not_found"
    assert str(missing) in caught.value.message


def test_environment_selected_missing_path_is_reported(tmp_path: Path) -> None:
    missing = tmp_path / "from-env.ini"

    with pytest.raises(ConfigFileNotFoundError):
        load_settings(environ={"SOUNDDL_CONFIG": str(missing)})


def test_invalid_ini_syntax_is_reported(tmp_path: Path) -> None:
    path = _write(tmp_path, "[main\nenabled = true\n")

    with pytest.raises(ConfigParseError) as caught:
        load_settings(path, environ={})

    assert caught.value.code == "config_parse_error"


def test_duplicate_option_is_rejected_by_strict_parser(tmp_path: Path) -> None:
    path = _write(tmp_path, "[main]\nenabled = true\nenabled = false\n")

    with pytest.raises(ConfigParseError):
        load_settings(path, environ={})


def test_unknown_section_is_rejected(tmp_path: Path) -> None:
    path = _write(tmp_path, "[unknown_section]\nvalue = 1\n")

    with pytest.raises(ConfigValidationError) as caught:
        load_settings(path, environ={})

    errors = caught.value.details["errors"]
    assert isinstance(errors, list)
    assert errors[0]["loc"] == "unknown_section"
    assert errors[0]["type"] == "unknown_section"


def test_unknown_option_is_rejected(tmp_path: Path) -> None:
    path = _write(tmp_path, "[search]\nunknown_option = 1\n")

    with pytest.raises(ConfigValidationError) as caught:
        load_settings(path, environ={})

    errors = caught.value.details["errors"]
    assert isinstance(errors, list)
    assert errors[0]["loc"] == "search.unknown_option"


def test_default_section_is_rejected(tmp_path: Path) -> None:
    path = _write(tmp_path, "[DEFAULT]\nenabled = false\n[main]\nenabled = true\n")

    with pytest.raises(ConfigValidationError) as caught:
        load_settings(path, environ={})

    errors = caught.value.details["errors"]
    assert isinstance(errors, list)
    assert errors[0]["loc"] == "DEFAULT"


@pytest.mark.parametrize(
    ("body", "loc_hint"),
    [
        ("[search]\ndefault_limit = 0\n", "search.default_limit"),
        ("[search]\ndefault_limit = 51\n", "search.default_limit"),
        ("[search]\ntimeout = 0\n", "search.timeout"),
        ("[search]\nmax_tracks_per_batch = 0\n", "search.max_tracks_per_batch"),
        ("[queue]\nmax_concurrent = 11\n", "queue.max_concurrent"),
        ("[queue]\nretry_attempts = 11\n", "queue.retry_attempts"),
        ("[queue]\nretry_backoff = 0.5\n", "queue.retry_backoff"),
        ("[queue]\nlease_ttl_seconds = 14\n", "queue.lease_ttl_seconds"),
        ("[queue]\nlease_ttl_seconds = 15\nheartbeat_interval_seconds = 10\n", "queue"),
        ("[download]\nquality = lossless\n", "download.quality"),
        ("[download]\nconnect_timeout = 0\n", "download.connect_timeout"),
        ("[download]\nresume = maybe\n", "download.resume"),
        ("[metadata]\npreferred_artwork_size = 10\n", "metadata.preferred_artwork_size"),
        ("[storage]\ntemporary_dir = relative/path\n", "storage.temporary_dir"),
        ("[audio]\nallowed_formats = mp3,exe\n", "audio.allowed_formats"),
        ("[audio]\nallowed_formats =\n", "audio.allowed_formats"),
        ("[matching]\nweight_isrc = 0\nweight_title = 0\nweight_artist = 0\n"
         "weight_duration = 0\nweight_album = 0\n", "matching"),
        ("[matching]\nweak_score = 0.9\nreview_score = 0.5\n", "matching"),
        ("[matching]\nduration_tolerance_ms = 1000\n", "matching.duration_tolerance_ms"),
        ("[websocket]\npoll_interval_ms = 1\n", "websocket.poll_interval_ms"),
        ("[main]\naudio_only = false\n", "main.audio_only"),
        ("[audio]\npreserve_original = false\n", "audio.preserve_original"),
        ("[audio]\ntranscode = true\n", "audio.transcode"),
        ("[audio]\nnormalize = true\n", "audio.normalize"),
        ("[library]\nhash_algorithm = md5\n", "library.hash_algorithm"),
    ],
)
def test_out_of_range_or_unsupported_values_are_rejected(
    tmp_path: Path, body: str, loc_hint: str
) -> None:
    path = _write(tmp_path, body)

    with pytest.raises(ConfigValidationError) as caught:
        load_settings(path, environ={})

    errors = caught.value.details["errors"]
    assert isinstance(errors, list)
    assert errors
    assert any(
        loc_hint in str(item.get("loc", "")) or loc_hint in str(item.get("msg", ""))
        for item in errors
    )


def test_effective_auto_import_requires_both_switches(tmp_path: Path) -> None:
    path = _write(tmp_path, "[main]\nauto_import = false\n[library]\nauto_import = true\n")

    settings = load_settings(path, environ={})

    assert settings.main.auto_import is False
    assert settings.library.auto_import is True
    assert settings.effective_auto_import is False


def test_frozen_settings_cannot_be_mutated() -> None:
    settings = load_settings(environ={})

    with pytest.raises(ValidationError):
        settings.search.default_limit = 5


def test_provider_environment_values_and_secret_masking(tmp_path: Path) -> None:
    path = _write(
        tmp_path,
        "\n".join(
            [
                "[spotify]",
                "enabled = true",
                "client_id = ${CID}",
                "client_secret = ${CSEC}",
                "user_authentication = true",
                "redirect_uri = ${REDIR}",
                "scopes = playlist-read-private, playlist-read-private",
                "[direct]",
                "enabled = false",
                "allowed_hosts = Example.com, ${CDN_HOST}",
                "[youtube]",
                "enabled = false",
                "[soundcloud]",
                "enabled = false",
            ]
        ),
        name="sounddl.providers.ini",
    )
    env = {
        "CID": "client-id-value",
        "CSEC": "super-secret-value",
        "REDIR": "http://localhost:8080/spotify/callback",
        "CDN_HOST": "CDN.example.org",
    }

    providers = load_provider_settings(path, environ=env)

    assert providers.configuration_problems() == {}
    assert providers.spotify.scopes == ("playlist-read-private",)
    assert providers.spotify.market is None
    assert providers.direct.allowed_hosts == ("example.com", "cdn.example.org")
    assert providers.spotify.client_secret is not None
    assert providers.spotify.client_secret.get_secret_value() == "super-secret-value"
    serialized = str(providers) + repr(providers) + providers.model_dump_json()
    assert "super-secret-value" not in serialized


def test_provider_missing_env_is_not_fatal(tmp_path: Path) -> None:
    path = _write(
        tmp_path,
        "[spotify]\nenabled = true\nclient_id = ${CID}\nclient_secret = ${CSEC}\n",
        name="sounddl.providers.ini",
    )

    providers = load_provider_settings(path, environ={})

    assert providers.spotify.client_id is None
    assert providers.spotify.client_secret is None
    assert providers.configuration_problems() == {
        "spotify": ("client_id", "client_secret"),
    }


def test_provider_unknown_option_is_rejected(tmp_path: Path) -> None:
    path = _write(
        tmp_path,
        "[direct]\nenabled = true\nunknown = 1\n",
        name="sounddl.providers.ini",
    )

    with pytest.raises(ConfigValidationError) as caught:
        load_provider_settings(path, environ={})

    errors = caught.value.details["errors"]
    assert isinstance(errors, list)
    assert errors[0]["loc"] == "direct.unknown"


@pytest.mark.parametrize(
    "body",
    [
        "[direct]\nallowed_hosts = https://example.com\n",
        "[direct]\nallowed_hosts = bad host\n",
        "[spotify]\nmarket = USA\n",
        "[spotify]\napi_base_url = http://api.spotify.com/v1\n",
        "[spotify]\nmax_rate_limit_retries = 11\n",
        "[spotify]\nmax_concurrent_requests = 0\n",
        "[youtube]\nenabled = true\nmax_results = 0\n",
        "[youtube]\nregion_code = USA\n",
        "[soundcloud]\nsearch_only = false\n",
    ],
)
def test_provider_invalid_values_are_rejected(tmp_path: Path, body: str) -> None:
    path = _write(tmp_path, body, name="sounddl.providers.ini")

    with pytest.raises(ConfigValidationError):
        load_provider_settings(path, environ={})


def test_provider_validation_error_does_not_leak_api_key(tmp_path: Path) -> None:
    path = _write(
        tmp_path,
        "[youtube]\nenabled = true\napi_key = super-secret-key\nmax_results = 0\n",
        name="sounddl.providers.ini",
    )

    with pytest.raises(ConfigValidationError) as caught:
        load_provider_settings(path, environ={})

    rendered = str(caught.value) + repr(caught.value.details)
    assert "super-secret-key" not in rendered
