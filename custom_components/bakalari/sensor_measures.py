"""Measures sensor for Bakalari."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass

from .children import Child
from .coordinator_measures import BakalariMeasuresCoordinator
from .entity import BakalariEntity

#: Measures kept in the ``measures`` attribute, newest first.
MEASURES_LIMIT = 100
#: Longest text kept per measure in the attributes.
MEASURE_TEXT_LIMIT = 500


def compact_measure(measure: dict[str, Any]) -> dict[str, Any]:
    """Return the attribute shape of one measure with the text trimmed."""
    text = str(measure.get("text") or "")[:MEASURE_TEXT_LIMIT]
    return {
        "school_year": str(measure.get("school_year") or ""),
        "semester": str(measure.get("semester") or ""),
        "date": measure.get("date"),
        "type_id": str(measure.get("type_id") or ""),
        "type_label": str(measure.get("type_label") or ""),
        "text": text,
        "is_praise": bool(measure.get("is_praise")),
    }


def summarize_measures(snapshot: list[Any]) -> dict[str, Any]:
    """Return the attributes derived from a measures snapshot (newest first)."""
    items = [compact_measure(m) for m in snapshot if isinstance(m, dict)]
    praises = sum(1 for m in items if m["is_praise"])

    by_year: dict[str, dict[str, int]] = {}
    for measure in items:
        bucket = by_year.setdefault(
            measure["school_year"], {"praises": 0, "reprimands": 0}
        )
        bucket["praises" if measure["is_praise"] else "reprimands"] += 1

    return {
        "praises": praises,
        "reprimands": len(items) - praises,
        "latest": items[0] if items else None,
        "measures": items[:MEASURES_LIMIT],
        "by_school_year": {
            year: by_year[year] for year in sorted(by_year, reverse=True)
        },
    }


class BakalariMeasuresSensor(BakalariEntity, SensorEntity):
    """Výchovná opatření of a child.

    State: number of measures (praises and reprimands) over the whole study.
    """

    _attr_icon = "mdi:medal"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _unrecorded_attributes = frozenset({"measures"})

    def __init__(self, coordinator: BakalariMeasuresCoordinator, child: Child) -> None:
        """Initialize the sensor for a specific child."""
        super().__init__(coordinator, child)
        self.coordinator = coordinator
        self._attr_unique_id = f"{coordinator.entry.entry_id}:{child.key}:measures"
        self._attr_name = f"Výchovná opatření - {child.short_name}"

    def _snapshot(self) -> list[Any]:
        return self.coordinator.select_measures(self.child.key)

    @property
    def native_value(self) -> int | None:
        """Return the number of measures, None before the first successful fetch."""
        if not self.coordinator.has_snapshot(self.child.key):
            return None
        return sum(1 for m in self._snapshot() if isinstance(m, dict))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the counters, the latest measure and the list for cards."""
        return {
            "child_key": self.child.key,
            **summarize_measures(self._snapshot()),
            "last_sync_ok": bool((self.coordinator.data or {}).get("last_sync_ok")),
        }
