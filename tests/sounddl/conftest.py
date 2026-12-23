"""Shared fixtures for SoundDL foundation tests."""

from __future__ import annotations

import pytest

from tests.sounddl.support.host import HostHarness, make_test_host


@pytest.fixture
def host() -> HostHarness:
    return make_test_host()
