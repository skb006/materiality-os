"""Shared pytest fixtures for materiality-os tests."""
from __future__ import annotations

import pytest


@pytest.fixture
def fixed_seed() -> int:
    """Single canonical seed reused across tests so Monte Carlo runs are
    bit-for-bit reproducible in CI."""
    return 42
