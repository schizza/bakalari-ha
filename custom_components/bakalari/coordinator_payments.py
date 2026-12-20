"""Payments coordinator for Bakalari.

Class fund (třídní fond): ``{"summary", "fund", "payment_info"}`` as returned by
``BakalariClient.async_get_classfund``.  The coordinator flattens the monthly
listing into items newest first and fires ``bakalari_new_payment`` for every
item it has not seen before.
"""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.core import callback

from .api import BakalariClient
from .const import MODULE_PAYMENTS
from .coordinator_base import BakalariChildSnapshotCoordinator

_LOGGER = logging.getLogger(__name__)

CONF_SCAN_INTERVAL_PAYMENTS = "scan_interval_payments"
PAYMENTS_DEFAULT_SCAN_INTERVAL = 21600

#: Fired once per new class fund item: ``{"child_key": str, "item": {...}}``.
EVENT_NEW_PAYMENT = "bakalari_new_payment"

# Identity of an item: the server sends no id, so date + text + amount it is.
PaymentKey = tuple[str, str, float]


def payment_item(raw: dict[str, Any]) -> dict[str, Any]:
    """Return the public shape of one class fund item.

    ``{"date", "description", "amount", "is_income"}`` with the date as
    ``YYYY-MM-DD`` (``None`` when the server sent none).
    """
    amount = float(raw.get("amount") or 0.0)
    return {
        "date": raw.get("date"),
        "description": str(raw.get("description") or ""),
        "amount": amount,
        "is_income": amount > 0,
    }


def payment_items(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    """Return every item of the snapshot as a flat list, newest first.

    Items without a date sort last; within a day the server order is kept.
    """
    fund = snapshot.get("fund") or {}
    flat = [
        payment_item(item)
        for month in fund.get("months") or []
        for item in month.get("items") or []
    ]
    return sorted(flat, key=lambda item: item["date"] or "", reverse=True)


def payment_key(item: dict[str, Any]) -> PaymentKey:
    """Return the identity used to detect new items."""
    return (str(item.get("date") or ""), item["description"], item["amount"])


class BakalariPaymentsCoordinator(BakalariChildSnapshotCoordinator):
    """Coordinator fetching the class fund snapshot per child.

    ``data["payments_by_child"]`` maps ``child_key`` to the snapshot.
    """

    module_name = "payments"
    required_module = MODULE_PAYMENTS
    require_module_confirmation = True
    data_key = "payments_by_child"
    conf_scan_interval = CONF_SCAN_INTERVAL_PAYMENTS
    default_scan_interval = PAYMENTS_DEFAULT_SCAN_INTERVAL

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        """Initialize the coordinator with an empty "seen items" cache."""
        super().__init__(*args, **kwargs)
        self._seen: dict[str, set[PaymentKey]] = {}

    async def _fetch_child(self, client: BakalariClient) -> dict[str, Any] | None:
        """Fetch the class fund snapshot of one child, ``None`` on failure."""
        snapshot = await client.async_get_classfund()
        if not snapshot:
            return None
        return snapshot

    def select_payments(self, child_key: str | None) -> dict[str, Any]:
        """Return the cached class fund snapshot of a child (empty when unknown)."""
        snapshot = self.select(child_key)
        return snapshot if snapshot is not None else {}

    def _on_snapshot(
        self, child_key: str, previous: Any, snapshot: dict[str, Any]
    ) -> None:
        """Fire ``bakalari_new_payment`` for items not seen before.

        The first snapshot after start only seeds the cache, so history is not
        replayed as new payments.
        """
        items = payment_items(snapshot)
        seen = self._seen.setdefault(child_key, set())
        if previous is None and not seen:
            seen.update(payment_key(item) for item in items)
            return
        # Oldest first so listeners receive new items in chronological order.
        for item in reversed(items):
            key = payment_key(item)
            if key in seen:
                continue
            seen.add(key)
            self._fire_new_payment(child_key, item)

    @callback
    def _fire_new_payment(self, child_key: str, item: dict[str, Any]) -> None:
        """Emit the Home Assistant event for a new class fund item."""
        _LOGGER.debug(
            "[class=%s module=%s] New class fund item for child_key=%s: %s",
            self.__class__.__name__,
            __name__,
            child_key,
            item,
        )
        self.hass.bus.async_fire(
            EVENT_NEW_PAYMENT, {"child_key": child_key, "item": item}
        )
