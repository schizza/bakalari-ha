"""Events sensor for Bakalari.

State: number of upcoming school events (occurrences). The attributes carry
the nearest one and a compact list of the upcoming ones.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass

from .children import Child
from .coordinator_events import BakalariEventsCoordinator
from .entity import BakalariEntity

#: Upper bound of the ``events`` attribute.
MAX_EVENTS = 50


class BakalariEventsSensor(BakalariEntity, SensorEntity):
    """Akce of a child: upcoming school events."""

    _attr_icon = "mdi:calendar-star"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _unrecorded_attributes = frozenset({"events"})

    def __init__(self, coordinator: BakalariEventsCoordinator, child: Child) -> None:
        """Initialize the sensor for a specific child."""
        super().__init__(coordinator, child)
        self.coordinator = coordinator
        self._attr_unique_id = f"{coordinator.entry.entry_id}:{child.key}:events"
        self._attr_name = f"Akce - {child.short_name}"

    def _upcoming(self) -> list[dict[str, Any]]:
        return self.coordinator.upcoming(self.child.key)

    @property
    def native_value(self) -> int | None:
        """Return the number of upcoming events, None before the first successful fetch."""
        if not self.coordinator.has_snapshot(self.child.key):
            return None
        return len(self._upcoming())

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the nearest event and the compact upcoming list."""
        upcoming = self._upcoming()
        return {
            "child_key": self.child.key,
            "upcoming_count": len(upcoming),
            "next": upcoming[0] if upcoming else None,
            "events": upcoming[:MAX_EVENTS],
            "last_sync_ok": bool((self.coordinator.data or {}).get("last_sync_ok")),
        }
