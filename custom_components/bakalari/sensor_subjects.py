"""Subjects sensor for Bakalari."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass

from .children import Child
from .coordinator_subjects import BakalariSubjectsCoordinator
from .entity import BakalariEntity


class BakalariSubjectsSensor(BakalariEntity, SensorEntity):
    """Předměty of a child."""

    _attr_icon = "mdi:book-education"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _unrecorded_attributes = frozenset({"subjects"})

    def __init__(self, coordinator: BakalariSubjectsCoordinator, child: Child) -> None:
        """Initialize the sensor for a specific child."""
        super().__init__(coordinator, child)
        self.coordinator = coordinator
        self._attr_unique_id = f"{coordinator.entry.entry_id}:{child.key}:subjects"
        self._attr_name = f"Předměty - {child.short_name}"

    def _snapshot(self) -> Any:
        return self.coordinator.select_subjects(self.child.key)

    @property
    def native_value(self) -> Any:
        """Return the state, None before the first successful fetch."""
        if not self.coordinator.has_snapshot(self.child.key):
            return None
        snap = self._snapshot()
        return len(snap)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the subjects snapshot for cards and templates."""
        snap = self._snapshot()
        return {
            "child_key": self.child.key,
            "subjects": snap,
            "last_sync_ok": bool((self.coordinator.data or {}).get("last_sync_ok")),
        }
