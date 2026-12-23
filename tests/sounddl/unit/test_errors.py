"""Error contract tests."""

from __future__ import annotations

import pytest

from modules.sounddl.core.errors import (
    ProviderNotFoundError,
    SoundDLError,
)


def test_error_exposes_stable_code_message_and_details() -> None:
    error = ProviderNotFoundError(
        "Provider 'x' is not registered",
        details={"provider_id": "x"},
    )

    assert isinstance(error, SoundDLError)
    assert error.code == "provider_not_found"
    assert error.message == "Provider 'x' is not registered"
    assert str(error) == "Provider 'x' is not registered"
    assert error.to_dict() == {
        "code": "provider_not_found",
        "message": "Provider 'x' is not registered",
        "details": {"provider_id": "x"},
    }


def test_error_copies_details_mapping() -> None:
    original = {"provider_id": "x"}
    error = SoundDLError("message", details=original)
    original["provider_id"] = "changed"

    assert error.details == {"provider_id": "x"}
    result = error.to_dict()
    result["details"]["provider_id"] = "changed-again"
    assert error.details == {"provider_id": "x"}


def test_error_message_must_not_be_empty() -> None:
    with pytest.raises(ValueError):
        SoundDLError("")
