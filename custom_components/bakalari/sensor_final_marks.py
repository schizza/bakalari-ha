"""FinalMarks sensor for Bakalari."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass

from .children import Child
from .coordinator_final_marks import BakalariFinalMarksCoordinator
from .entity import BakalariEntity


class BakalariFinalMarksSensor(BakalariEntity, SensorEntity):
    """Vysvědčení of a child."""

    _attr_icon = "mdi:certificate"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _unrecorded_attributes = frozenset({"terms"})

    def __init__(
        self, coordinator: BakalariFinalMarksCoordinator, child: Child
    ) -> None:
        """Initialize the sensor for a specific child."""
        super().__init__(coordinator, child)
        self.coordinator = coordinator
        self._attr_unique_id = f"{coordinator.entry.entry_id}:{child.key}:final_marks"
        self._attr_name = f"Vysvědčení - {child.short_name}"

    def _snapshot(self) -> Any:
        return self.coordinator.select_final_marks(self.child.key)

    @property
    def native_value(self) -> Any:
        """Return the state, None before the first successful fetch."""
        if not self.coordinator.has_snapshot(self.child.key):
            return None
        snap = self._snapshot()
        return len(snap)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the final marks snapshot for cards and templates."""
        snap = self._snapshot()
        return {
            "child_key": self.child.key,
            "terms": snap,
            "last_sync_ok": bool((self.coordinator.data or {}).get("last_sync_ok")),
        }
