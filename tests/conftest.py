"""Shared pytest configuration.

The package is installed editable, so ``custom_components`` is found through an
import hook whose ``__path__`` entry is not a directory.
Home Assistant's loader lists that directory to discover custom integrations,
so point the package at the real folder before any integration is set up.
"""

from pathlib import Path

import custom_components

custom_components.__path__ = [
    str(Path(__file__).resolve().parents[1] / "custom_components")
]
