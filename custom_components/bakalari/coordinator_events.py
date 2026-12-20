"""Events coordinator for Bakalari.

School events of the child for the school year (``EventList.json()``).
"""

from __future__ import annotations

import logging
from typing import Any

from .api import BakalariClient
from .const import MODULE_EVENTS
from .coordinator_base import BakalariChildSnapshotCoordinator

_LOGGER = logging.getLogger(__name__)

CONF_SCAN_INTERVAL_EVENTS = "scan_interval_events"
EVENTS_DEFAULT_SCAN_INTERVAL = 21600


class BakalariEventsCoordinator(BakalariChildSnapshotCoordinator):
    """Coordinator fetching the events snapshot per child.

    ``data["events_by_child"]`` maps ``child_key`` to the snapshot.
    """

    module_name = "events"
    required_module = MODULE_EVENTS
    require_module_confirmation = False
    data_key = "events_by_child"
    conf_scan_interval = CONF_SCAN_INTERVAL_EVENTS
    default_scan_interval = EVENTS_DEFAULT_SCAN_INTERVAL

    async def _fetch_child(self, client: BakalariClient) -> list[dict[str, Any]] | None:
        """Fetch the events snapshot of one child, ``None`` on failure."""
        snapshot = await client.async_get_events()
        if snapshot is None:
            return None
        return snapshot

    def select_events(self, child_key: str | None) -> list[dict[str, Any]]:
        """Return the cached events snapshot of a child (empty when unknown)."""
        snapshot = self.select(child_key)
        return snapshot if snapshot is not None else []
