"""Shared pytest configuration.

The package is installed editable, so ``custom_components`` is found through an
import hook whose ``__path__`` entry is not a directory.
Home Assistant's loader lists that directory to discover custom integrations,
so point the package at the real folder before any integration is set up.
"""

from pathlib import Path
from unittest.mock import patch

import custom_components
import pytest

from tests import fakes

custom_components.__path__ = [
    str(Path(__file__).resolve().parents[1] / "custom_components")
]


@pytest.fixture
def fake_api():
    """Replace the library classes the client instantiates."""
    with (
        patch("custom_components.bakalari.api.Bakalari", fakes.FakeLib),
        patch("custom_components.bakalari.api.Komens", fakes.FakeKomens),
        patch("custom_components.bakalari.api.Timetable", fakes.FakeTimetable),
        patch("custom_components.bakalari.api.Marks", fakes.FakeMarks),
        patch("custom_components.bakalari.api.Absence", fakes.FakeAbsence),
    ):
        yield
