"""Substitutions coordinator for Bakalari.

Timetable changes (``SubstitutionReport.as_dict()``: ``date_from``, ``date_to``, ``changes``) for the next 14 days.
"""

from __future__ import annotations

import logging
from typing import Any

from .api import BakalariClient
from .const import MODULE_SUBSTITUTIONS
from .coordinator_base import BakalariChildSnapshotCoordinator

_LOGGER = logging.getLogger(__name__)

CONF_SCAN_INTERVAL_SUBSTITUTIONS = "scan_interval_substitutions"
SUBSTITUTIONS_DEFAULT_SCAN_INTERVAL = 3600


class BakalariSubstitutionsCoordinator(BakalariChildSnapshotCoordinator):
    """Coordinator fetching the substitutions snapshot per child.

    ``data["substitutions_by_child"]`` maps ``child_key`` to the snapshot.
    """

    module_name = "substitutions"
    required_module = MODULE_SUBSTITUTIONS
    require_module_confirmation = False
    data_key = "substitutions_by_child"
    conf_scan_interval = CONF_SCAN_INTERVAL_SUBSTITUTIONS
    default_scan_interval = SUBSTITUTIONS_DEFAULT_SCAN_INTERVAL

    async def _fetch_child(self, client: BakalariClient) -> dict[str, Any] | None:
        """Fetch the substitutions snapshot of one child, ``None`` on failure."""
        snapshot = await client.async_get_substitutions()
        if not snapshot:
            return None
        return snapshot

    def select_substitutions(self, child_key: str | None) -> dict[str, Any]:
        """Return the cached substitutions snapshot of a child (empty when unknown)."""
        snapshot = self.select(child_key)
        return snapshot if snapshot is not None else {}
