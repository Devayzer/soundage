"""Redaction of credentials in log messages and structured values."""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping

from pydantic import SecretStr

REDACTED = "[REDACTED]"


def _is_sensitive_key(key: str) -> bool:
    normalized = re.sub(r"[^a-z0-9]", "", key.casefold())
    fragments = (
        "token",
        "secret",
        "password",
        "passwd",
        "apikey",
        "authorization",
        "cookie",
        "signature",
        "credential",
    )
    return any(fragment in normalized for fragment in fragments)


_AUTHORIZATION_HEADER_RE = re.compile(
    r"(?im)\b(authorization)\s*[:=]\s*[^\r\n]+",
)
_COOKIE_HEADER_RE = re.compile(
    r"(?im)\b(cookie|set-cookie)\s*[:=]\s*[^\r\n]+",
)
_AUTH_SCHEME_RE = re.compile(
    r"(?i)\b(Bearer|Basic|OAuth)\s+[A-Za-z0-9._~+/=-]+",
)
_KEY_VALUE_RE = re.compile(
    r"""(?ix)
    (?P<prefix>
        ["']?
        (?:
            access[_-]?token | refresh[_-]?token | client[_-]?secret |
            api[_-]?key | x-api-key | password | passwd | authorization |
            secret | token | signature | sig | x-amz-[a-z0-9-]+
        )
        ["']?\s*[:=]\s*["']?
    )
    [^\s"',&;]+
    """,
)


def redact_text(text: str) -> str:
    """Return ``text`` with common credential patterns replaced."""
    text = _AUTHORIZATION_HEADER_RE.sub(r"\1: " + REDACTED, text)
    text = _COOKIE_HEADER_RE.sub(r"\1: " + REDACTED, text)
    text = _AUTH_SCHEME_RE.sub(r"\1 " + REDACTED, text)
    text = _KEY_VALUE_RE.sub(r"\g<prefix>" + REDACTED, text)
    return text


def _redact_nested(value: object) -> object:
    if isinstance(value, SecretStr):
        return REDACTED
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, Mapping):
        plain = {str(key): nested for key, nested in value.items()}
        return redact_mapping(plain)
    if isinstance(value, (list, tuple)):
        return [_redact_nested(item) for item in value]
    return value


def redact_mapping(mapping: Mapping[str, object]) -> dict[str, object]:
    """Recursively redact a mapping that may be written to a log."""
    result: dict[str, object] = {}
    for key, value in mapping.items():
        key_text = str(key)
        result[key_text] = REDACTED if _is_sensitive_key(key_text) else _redact_nested(value)
    return result


_STANDARD_RECORD_FIELDS = frozenset(
    {
        "name",
        "msg",
        "args",
        "levelname",
        "levelno",
        "pathname",
        "filename",
        "module",
        "exc_info",
        "exc_text",
        "stack_info",
        "lineno",
        "funcName",
        "created",
        "msecs",
        "relativeCreated",
        "thread",
        "threadName",
        "processName",
        "process",
        "taskName",
        "message",
        "asctime",
    },
)


class RedactingFilter(logging.Filter):
    """Logging filter that scrubs the formatted message and extra fields."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact_text(record.getMessage())
        record.args = ()
        if record.exc_info is not None:
            formatter = logging.Formatter()
            record.exc_text = redact_text(formatter.formatException(record.exc_info))
        for key, value in list(record.__dict__.items()):
            if key in _STANDARD_RECORD_FIELDS or key.startswith("_"):
                continue
            if _is_sensitive_key(key):
                record.__dict__[key] = REDACTED
            elif isinstance(value, str):
                record.__dict__[key] = redact_text(value)
            elif isinstance(value, Mapping):
                record.__dict__[key] = redact_mapping(value)
        return True
