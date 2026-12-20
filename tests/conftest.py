"""Shared pytest configuration.

The package is installed editable, so ``custom_components`` is found through an
import hook whose ``__path__`` entry is not a directory.
Home Assistant's loader lists that directory to discover custom integrations,
so point the package at the real folder before any integration is set up.
"""

import logging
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
        patch("custom_components.bakalari.api.User", fakes.FakeUser),
        patch("custom_components.bakalari.api.Substitutions", fakes.FakeSubstitutions),
        patch("custom_components.bakalari.api.Events", fakes.FakeEvents),
        patch("custom_components.bakalari.api.Subjects", fakes.FakeSubjects),
        patch("custom_components.bakalari.api.Measures", fakes.FakeMeasures),
        patch("custom_components.bakalari.api.FinalMarks", fakes.FakeFinalMarks),
        patch("custom_components.bakalari.api.Payments", fakes.FakePayments),
    ):
        yield


@pytest.fixture(autouse=True)
def reset_module_payloads():
    """Start every test with empty module payloads."""
    fakes.PAYLOADS.clear()
    yield
    fakes.PAYLOADS.clear()


@pytest.fixture(autouse=True)
def restore_integration_loggers():
    """Undo what async_setup does to the loggers.

    The integration attaches its own handler and stops propagation on its
    logger and on the library's, which hides later log records from caplog.
    """
    names = ("custom_components.bakalari", "async_bakalari_api")
    saved = {
        name: (logger.handlers[:], logger.propagate, logger.level)
        for name in names
        if (logger := logging.getLogger(name))
    }
    yield
    for name, (handlers, propagate, level) in saved.items():
        logger = logging.getLogger(name)
        logger.handlers[:] = handlers
        logger.propagate = propagate
        logger.setLevel(level)
