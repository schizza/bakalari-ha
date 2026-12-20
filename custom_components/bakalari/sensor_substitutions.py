"""Substitutions sensor for Bakalari."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass

from .children import Child
from .coordinator_substitutions import BakalariSubstitutionsCoordinator
from .entity import BakalariEntity


class BakalariSubstitutionsSensor(BakalariEntity, SensorEntity):
    """Suplování of a child."""

    _attr_icon = "mdi:swap-horizontal"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _unrecorded_attributes = frozenset({"changes"})

    def __init__(
        self, coordinator: BakalariSubstitutionsCoordinator, child: Child
    ) -> None:
        """Initialize the sensor for a specific child."""
        super().__init__(coordinator, child)
        self.coordinator = coordinator
        self._attr_unique_id = f"{coordinator.entry.entry_id}:{child.key}:substitutions"
        self._attr_name = f"Suplování - {child.short_name}"

    def _snapshot(self) -> Any:
        return self.coordinator.select_substitutions(self.child.key)

    @property
    def native_value(self) -> Any:
        """Return the state, None before the first successful fetch."""
        if not self.coordinator.has_snapshot(self.child.key):
            return None
        snap = self._snapshot()
        return len(snap.get("changes") or [])

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the substitutions snapshot for cards and templates."""
        snap = self._snapshot()
        return {
            "child_key": self.child.key,
            "date_from": snap.get("date_from"),
            "date_to": snap.get("date_to"),
            "changes": snap.get("changes") or [],
            "last_sync_ok": bool((self.coordinator.data or {}).get("last_sync_ok")),
        }
