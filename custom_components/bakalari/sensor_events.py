"""Events sensor for Bakalari."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass

from .children import Child
from .coordinator_events import BakalariEventsCoordinator
from .entity import BakalariEntity


class BakalariEventsSensor(BakalariEntity, SensorEntity):
    """Akce of a child."""

    _attr_icon = "mdi:calendar-star"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _unrecorded_attributes = frozenset({"events"})

    def __init__(self, coordinator: BakalariEventsCoordinator, child: Child) -> None:
        """Initialize the sensor for a specific child."""
        super().__init__(coordinator, child)
        self.coordinator = coordinator
        self._attr_unique_id = f"{coordinator.entry.entry_id}:{child.key}:events"
        self._attr_name = f"Akce - {child.short_name}"

    def _snapshot(self) -> Any:
        return self.coordinator.select_events(self.child.key)

    @property
    def native_value(self) -> Any:
        """Return the state, None before the first successful fetch."""
        if not self.coordinator.has_snapshot(self.child.key):
            return None
        snap = self._snapshot()
        return len(snap)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the events snapshot for cards and templates."""
        snap = self._snapshot()
        return {
            "child_key": self.child.key,
            "events": snap,
            "last_sync_ok": bool((self.coordinator.data or {}).get("last_sync_ok")),
        }
