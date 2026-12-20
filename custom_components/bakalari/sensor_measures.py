"""Measures sensor for Bakalari."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass

from .children import Child
from .coordinator_measures import BakalariMeasuresCoordinator
from .entity import BakalariEntity


class BakalariMeasuresSensor(BakalariEntity, SensorEntity):
    """Výchovná opatření of a child."""

    _attr_icon = "mdi:medal"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _unrecorded_attributes = frozenset({"measures"})

    def __init__(self, coordinator: BakalariMeasuresCoordinator, child: Child) -> None:
        """Initialize the sensor for a specific child."""
        super().__init__(coordinator, child)
        self.coordinator = coordinator
        self._attr_unique_id = f"{coordinator.entry.entry_id}:{child.key}:measures"
        self._attr_name = f"Výchovná opatření - {child.short_name}"

    def _snapshot(self) -> Any:
        return self.coordinator.select_measures(self.child.key)

    @property
    def native_value(self) -> Any:
        """Return the state, None before the first successful fetch."""
        if not self.coordinator.has_snapshot(self.child.key):
            return None
        snap = self._snapshot()
        return len(snap)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the measures snapshot for cards and templates."""
        snap = self._snapshot()
        return {
            "child_key": self.child.key,
            "measures": snap,
            "last_sync_ok": bool((self.coordinator.data or {}).get("last_sync_ok")),
        }
