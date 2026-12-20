"""FinalMarks coordinator for Bakalari.

Certificates of the whole study, oldest first (``CertificateTerms.json()``).
The current half year appears as an open term (``closed`` False) with empty
marks and no average until the school closes it.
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


def _terms(snapshot: Any) -> list[dict[str, Any]]:
    """Return the well-formed terms of a snapshot, oldest first."""
    if not isinstance(snapshot, list):
        return []
    return [term for term in snapshot if isinstance(term, dict)]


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

    def select_terms(self, child_key: str | None) -> list[dict[str, Any]]:
        """Return the well-formed terms of a child, oldest first."""
        return _terms(self.select(child_key))

    def latest_closed(self, child_key: str | None) -> dict[str, Any] | None:
        """Return the most recent closed term, ``None`` without one."""
        for term in reversed(self.select_terms(child_key)):
            if term.get("closed"):
                return term
        return None

    def current_open(self, child_key: str | None) -> dict[str, Any] | None:
        """Return the most recent open (not closed) term, ``None`` without one."""
        for term in reversed(self.select_terms(child_key)):
            if not term.get("closed"):
                return term
        return None
