"""Subjects coordinator for Bakalari.

Subjects with the teacher contacts (``SubjectList.json()``).
"""

from __future__ import annotations

import logging
from typing import Any

from .api import BakalariClient
from .const import MODULE_SUBJECTS
from .coordinator_base import BakalariChildSnapshotCoordinator

_LOGGER = logging.getLogger(__name__)

CONF_SCAN_INTERVAL_SUBJECTS = "scan_interval_subjects"
SUBJECTS_DEFAULT_SCAN_INTERVAL = 86400


class BakalariSubjectsCoordinator(BakalariChildSnapshotCoordinator):
    """Coordinator fetching the subjects snapshot per child.

    ``data["subjects_by_child"]`` maps ``child_key`` to the snapshot.
    """

    module_name = "subjects"
    required_module = MODULE_SUBJECTS
    require_module_confirmation = False
    data_key = "subjects_by_child"
    conf_scan_interval = CONF_SCAN_INTERVAL_SUBJECTS
    default_scan_interval = SUBJECTS_DEFAULT_SCAN_INTERVAL

    async def _fetch_child(self, client: BakalariClient) -> list[dict[str, Any]] | None:
        """Fetch the subjects snapshot of one child, ``None`` on failure."""
        snapshot = await client.async_get_subjects()
        if snapshot is None:
            return None
        return snapshot

    def select_subjects(self, child_key: str | None) -> list[dict[str, Any]]:
        """Return the cached subjects snapshot of a child (empty when unknown)."""
        snapshot = self.select(child_key)
        return snapshot if snapshot is not None else []
