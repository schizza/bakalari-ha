"""Coordinator-based homeworks sensor for Bakalari."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass

from .children import Child
from .coordinator_homeworks import BakalariHomeworksCoordinator
from .entity import BakalariEntity


class BakalariHomeworksSensor(BakalariEntity, SensorEntity):
    """Sensor showing the number of active unfinished homeworks for a child."""

    _attr_icon = "mdi:book-open-variant"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _unrecorded_attributes = frozenset({"homeworks"})

    def __init__(self, coordinator: BakalariHomeworksCoordinator, child: Child) -> None:
        """Initialize the sensor for a specific child."""
        super().__init__(coordinator, child)
        self._attr_unique_id = f"{coordinator.entry.entry_id}:{child.key}:homeworks"
        self._attr_name = f"Úkoly - {child.short_name}"

    @property
    def native_value(self) -> int | None:
        """Return the number of active unfinished homeworks, or None before the first successful fetch."""
        coord: BakalariHomeworksCoordinator = self.coordinator  # pyright: ignore[reportAssignmentType]
        if not coord.has_snapshot(self.child.key):
            return None
        return coord.select_active_count(self.child.key)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the homeworks as attributes for cards and templates."""
        coord: BakalariHomeworksCoordinator = self.coordinator  # pyright: ignore[reportAssignmentType]
        items = coord.select_homeworks(self.child.key)
        return {
            "child_key": self.child.key,
            "homeworks": items,
            "total_homeworks_cached": len(items),
        }
