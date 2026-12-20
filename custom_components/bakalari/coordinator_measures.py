"""Measures coordinator for Bakalari.

Pedagogical measures, praises and reprimands, newest first (``MeasureList.json()``).
"""

from __future__ import annotations

import logging
from typing import Any

from .api import BakalariClient
from .const import MODULE_MARKS
from .coordinator_base import BakalariChildSnapshotCoordinator

_LOGGER = logging.getLogger(__name__)

CONF_SCAN_INTERVAL_MEASURES = "scan_interval_measures"
MEASURES_DEFAULT_SCAN_INTERVAL = 86400


class BakalariMeasuresCoordinator(BakalariChildSnapshotCoordinator):
    """Coordinator fetching the measures snapshot per child.

    ``data["measures_by_child"]`` maps ``child_key`` to the snapshot.
    """

    module_name = "measures"
    required_module = MODULE_MARKS
    require_module_confirmation = False
    data_key = "measures_by_child"
    conf_scan_interval = CONF_SCAN_INTERVAL_MEASURES
    default_scan_interval = MEASURES_DEFAULT_SCAN_INTERVAL

    async def _fetch_child(self, client: BakalariClient) -> list[dict[str, Any]] | None:
        """Fetch the measures snapshot of one child, ``None`` on failure."""
        snapshot = await client.async_get_measures()
        if snapshot is None:
            return None
        return snapshot

    def select_measures(self, child_key: str | None) -> list[dict[str, Any]]:
        """Return the cached measures snapshot of a child (empty when unknown)."""
        snapshot = self.select(child_key)
        return snapshot if snapshot is not None else []
