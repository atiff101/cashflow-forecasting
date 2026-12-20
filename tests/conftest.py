"""Shared pytest helpers. pytest loads this file automatically."""

from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def fixture_bytes():
    """Read a test file from tests/fixtures by name."""
    def read(name):
        return (FIXTURES / name).read_bytes()
    return read