"""Host logger integration and credential redaction tests."""

from __future__ import annotations

import logging

import pytest
from pydantic import SecretStr

from modules.sounddl.core.logging import SoundDLLoggerFactory
from modules.sounddl.core.redaction import (
    REDACTED,
    RedactingFilter,
    redact_mapping,
    redact_text,
)
from tests.sounddl.support.host import HostHarness


def test_logger_factory_uses_host_factory_and_preserves_handler(host: HostHarness) -> None:
    factory = SoundDLLoggerFactory(host.logging)

    logger = factory.get_logger("runtime")
    logger.info("started")

    assert host.logging.requested_names == ["sounddl.runtime"]
    assert host.logging.messages == ["started"]
    assert len(logger.handlers) == 1
    assert _has_redacting_filter(logger)


def _has_redacting_filter(logger: logging.Logger) -> bool:
    return any(isinstance(item, RedactingFilter) for item in logger.filters)


def test_logger_factory_does_not_duplicate_filter(host: HostHarness) -> None:
    factory = SoundDLLoggerFactory(host.logging)
    logger = factory.get_logger("runtime")
    factory.get_logger("runtime")

    assert sum(isinstance(item, RedactingFilter) for item in logger.filters) == 1


def test_logger_factory_falls_back_to_stdlib_without_host() -> None:
    factory = SoundDLLoggerFactory(None, namespace="sounddl-test-fallback")

    logger = factory.get_logger("config")

    assert logger.name == "sounddl-test-fallback.config"
    assert _has_redacting_filter(logger)


def test_invalid_logger_component_is_rejected() -> None:
    factory = SoundDLLoggerFactory(None)

    with pytest.raises(ValueError):
        factory.get_logger("bad name")


def test_logging_redacts_formatted_message_and_embedded_tokens(host: HostHarness) -> None:
    factory = SoundDLLoggerFactory(host.logging)
    logger = factory.get_logger("security")

    logger.info(
        "Authorization: Bearer top-secret-token; call https://cdn.example/file?token=abc123&sig=secret-sig"
    )
    logger.info("client_secret=%s", "very-secret-value")

    rendered = "\n".join(host.logging.messages)
    for secret in ("top-secret-token", "abc123", "secret-sig", "very-secret-value"):
        assert secret not in rendered
    assert REDACTED in rendered


def test_logging_redacts_exception_text(host: HostHarness) -> None:
    factory = SoundDLLoggerFactory(host.logging)
    logger = factory.get_logger("security")

    try:
        raise RuntimeError("Authorization: Bearer hidden-in-exception")
    except RuntimeError:
        logger.exception("request failed")

    record = host.logging.records[-1]
    assert record.exc_text is not None
    assert "hidden-in-exception" not in record.exc_text


def test_logging_redacts_sensitive_extra_fields(host: HostHarness) -> None:
    factory = SoundDLLoggerFactory(host.logging)
    logger = factory.get_logger("security")

    logger.info(
        "provider configured",
        extra={"api_key": "extra-secret", "request_id": "ok-1", "headers": {"Authorization": "Bearer x"}},
    )

    record = host.logging.records[-1]
    record_dict = record.__dict__
    assert record_dict["api_key"] == REDACTED
    assert record_dict["request_id"] == "ok-1"
    assert record_dict["headers"] == {"Authorization": REDACTED}


def test_redact_mapping_is_recursive_and_hides_secret_objects() -> None:
    value = {
        "token": "token-value",
        "nested": {"password": "password-value", "safe": "hello"},
        "items": [{"client_secret": "secret-value"}, "Bearer raw-token"],
        "secret_obj": SecretStr("hidden"),
        "display": "api_key=abc",
    }

    redacted = redact_mapping(value)

    assert redacted["token"] == REDACTED
    assert redacted["nested"] == {"password": REDACTED, "safe": "hello"}
    assert redacted["items"] == [{"client_secret": REDACTED}, "Bearer " + REDACTED]
    assert redacted["secret_obj"] == REDACTED
    assert redacted["display"] == "api_key=" + REDACTED
    rendered = str(redacted)
    assert "token-value" not in rendered
    assert "password-value" not in rendered
    assert "secret-value" not in rendered
    assert "hidden" not in rendered
    assert "raw-token" not in rendered
    assert "abc" not in rendered


def test_redact_text_handles_common_headers_and_query_parameters() -> None:
    text = (
        "Cookie: sessionid=abc; theme=dark\n"
        "X-Api-Key: key-123\n"
        "https://example.test/a?access_token=at-1&refresh_token=rt-2&safe=visible"
    )

    redacted = redact_text(text)

    for secret in ("sessionid=abc", "key-123", "at-1", "rt-2"):
        assert secret not in redacted
    assert "safe=visible" in redacted
