"""FinalMarks coordinator for Bakalari.

Certificates of the whole study, oldest first (``CertificateTerms.json()``).
"""

from __future__ import annotations

import logging
from typing import Any

from .api import BakalariClient
from .const import MODULE_MARKS
from .coordinator_base import BakalariChildSnapshotCoordinator

_LOGGER = logging.getLogger(__name__)

CONF_SCAN_INTERVAL_FINAL_MARKS = "scan_interval_final_marks"
FINAL_MARKS_DEFAULT_SCAN_INTERVAL = 86400


class BakalariFinalMarksCoordinator(BakalariChildSnapshotCoordinator):
    """Coordinator fetching the final marks snapshot per child.

    ``data["final_marks_by_child"]`` maps ``child_key`` to the snapshot.
    """

    module_name = "final marks"
    required_module = MODULE_MARKS
    require_module_confirmation = False
    data_key = "final_marks_by_child"
    conf_scan_interval = CONF_SCAN_INTERVAL_FINAL_MARKS
    default_scan_interval = FINAL_MARKS_DEFAULT_SCAN_INTERVAL

    async def _fetch_child(self, client: BakalariClient) -> list[dict[str, Any]] | None:
        """Fetch the final marks snapshot of one child, ``None`` on failure."""
        snapshot = await client.async_get_final_marks()
        if snapshot is None:
            return None
        return snapshot

    def select_final_marks(self, child_key: str | None) -> list[dict[str, Any]]:
        """Return the cached final marks snapshot of a child (empty when unknown)."""
        snapshot = self.select(child_key)
        return snapshot if snapshot is not None else []
