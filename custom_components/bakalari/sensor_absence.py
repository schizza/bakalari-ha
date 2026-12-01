"""Absence sensor for Bakalari."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.const import PERCENTAGE

from .children import Child
from .coordinator_absence import BakalariAbsenceCoordinator
from .entity import BakalariEntity


def _percent(value: Any) -> float | None:
    """Convert a fraction from the library (0.18) to percent (18.0)."""
    if value is None:
        return None
    try:
        return round(float(value) * 100, 2)
    except (TypeError, ValueError):
        return None


def _with_percent(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return copies of the items with ``percentage`` converted to percent."""
    return [{**item, "percentage": _percent(item.get("percentage"))} for item in items]


class BakalariAbsenceSensor(BakalariEntity, SensorEntity):
    """Absence of a child.

    State: overall missed share of the taught lessons in percent, computed from
    the per-subject breakdown. Unknown when the school does not expose it
    (permission ``ShowAbsencePercentage``); the counters are then still in the
    attributes.
    """

    _attr_icon = "mdi:account-clock"
    _attr_has_entity_name = True
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 1

    def __init__(self, coordinator: BakalariAbsenceCoordinator, child: Child) -> None:
        """Initialize the sensor for a specific child."""
        super().__init__(coordinator, child)
        self.coordinator = coordinator
        self._attr_unique_id = f"{coordinator.entry.entry_id}:{child.key}:absence"
        self._attr_name = f"Absence - {child.short_name}"

    def _snapshot(self) -> dict[str, Any]:
        return self.coordinator.select_absence(self.child.key)

    @property
    def native_value(self) -> float | None:
        """Return the overall absence percentage."""
        return _percent(self._snapshot().get("percentage"))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return counters, thresholds and the per-day / per-subject breakdown."""
        snap = self._snapshot()
        totals: dict[str, Any] = snap.get("totals") or {}
        days: list[dict[str, Any]] = snap.get("days") or []
        per_day = [
            d
            for d in days
            if d.get("absent")
            or d.get("late")
            or d.get("soon")
            or d.get("school")
            or d.get("distance_teaching")
        ]

        return {
            "child_key": self.child.key,
            # Per-day counters summed over the school year
            "excused": totals.get("ok", 0),
            "unexcused": totals.get("missed", 0),
            "unsolved": totals.get("unsolved", 0),
            "late": totals.get("late", 0),
            "soon": totals.get("soon", 0),
            "school": totals.get("school", 0),
            "distance_teaching": totals.get("distance_teaching", 0),
            "absent_total": totals.get("absent", 0),
            # Per-subject derived values (None without ShowAbsencePercentage)
            "lessons_total": snap.get("lessons_total"),
            "absences_total": snap.get("absences_total"),
            "percentage_threshold": _percent(snap.get("percentage_threshold")),
            "over_threshold": snap.get("over_threshold"),
            "has_subjects": bool(snap.get("has_subjects")),
            "per_subject": _with_percent(snap.get("subjects") or []),
            "per_day": per_day,
            "days_with_absence": len(per_day),
            "last_sync_ok": bool((self.coordinator.data or {}).get("last_sync_ok")),
        }
