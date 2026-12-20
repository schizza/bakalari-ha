"""Payments coordinator for Bakalari.

Class fund: ``{"summary", "fund", "payment_info"}``.
"""

from __future__ import annotations

import logging
from typing import Any

from .api import BakalariClient
from .const import MODULE_PAYMENTS
from .coordinator_base import BakalariChildSnapshotCoordinator

_LOGGER = logging.getLogger(__name__)

CONF_SCAN_INTERVAL_PAYMENTS = "scan_interval_payments"
PAYMENTS_DEFAULT_SCAN_INTERVAL = 21600


class BakalariPaymentsCoordinator(BakalariChildSnapshotCoordinator):
    """Coordinator fetching the payments snapshot per child.

    ``data["payments_by_child"]`` maps ``child_key`` to the snapshot.
    """

    module_name = "payments"
    required_module = MODULE_PAYMENTS
    require_module_confirmation = True
    data_key = "payments_by_child"
    conf_scan_interval = CONF_SCAN_INTERVAL_PAYMENTS
    default_scan_interval = PAYMENTS_DEFAULT_SCAN_INTERVAL

    async def _fetch_child(self, client: BakalariClient) -> dict[str, Any] | None:
        """Fetch the payments snapshot of one child, ``None`` on failure."""
        snapshot = await client.async_get_classfund()
        if not snapshot:
            return None
        return snapshot

    def select_payments(self, child_key: str | None) -> dict[str, Any]:
        """Return the cached payments snapshot of a child (empty when unknown)."""
        snapshot = self.select(child_key)
        return snapshot if snapshot is not None else {}
