"""Payments sensor for Bakalari."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass

from .children import Child
from .coordinator_payments import BakalariPaymentsCoordinator
from .entity import BakalariEntity


class BakalariPaymentsSensor(BakalariEntity, SensorEntity):
    """Třídní fond of a child."""

    _attr_icon = "mdi:piggy-bank"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = "CZK"
    _unrecorded_attributes = frozenset({"fund"})

    def __init__(self, coordinator: BakalariPaymentsCoordinator, child: Child) -> None:
        """Initialize the sensor for a specific child."""
        super().__init__(coordinator, child)
        self.coordinator = coordinator
        self._attr_unique_id = f"{coordinator.entry.entry_id}:{child.key}:classfund"
        self._attr_name = f"Třídní fond - {child.short_name}"

    def _snapshot(self) -> Any:
        return self.coordinator.select_payments(self.child.key)

    @property
    def native_value(self) -> Any:
        """Return the state, None before the first successful fetch."""
        if not self.coordinator.has_snapshot(self.child.key):
            return None
        snap = self._snapshot()
        return (snap.get("summary") or {}).get("balance")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the payments snapshot for cards and templates."""
        snap = self._snapshot()
        return {
            "child_key": self.child.key,
            "summary": snap.get("summary") or {},
            "fund": snap.get("fund") or {},
            "payment_info": snap.get("payment_info"),
            "last_sync_ok": bool((self.coordinator.data or {}).get("last_sync_ok")),
        }
