"""Substitutions sensor for Bakalari.

State: number of timetable changes today and tomorrow. The attributes carry
a compact list of every change in the 14-day window and per-day counters.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.util import dt as dt_util

from .children import Child
from .coordinator_substitutions import BakalariSubstitutionsCoordinator
from .entity import BakalariEntity

#: Upper bound of the ``changes`` attribute. Changes are sorted by day, so the
#: furthest days are dropped first. Fourteen days rarely hold more than 50.
MAX_CHANGES = 80
#: Longest description kept in the ``changes`` attribute.
DESCRIPTION_LIMIT = 200

_UNKNOWN_MINUTES = 24 * 60


def _trim(value: Any, limit: int) -> str | None:
    """Return the text cut to ``limit`` characters, ``None`` when empty."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if len(text) <= limit:
        return text
    return text[: limit - 3].rstrip() + "..."


def _minutes(value: str | None) -> int:
    """Return minutes since midnight of an ``H:MM`` text, a day when unknown."""
    if not value:
        return _UNKNOWN_MINUTES
    try:
        hours, minutes = str(value).strip().split(":")[:2]
        return int(hours) * 60 + int(minutes)
    except ValueError:
        return _UNKNOWN_MINUTES


def _begin_end(change: dict[str, Any]) -> tuple[str | None, str | None]:
    """Return begin and end time, falling back to the ``time`` range text."""
    begin = change.get("begin_time") or None
    end = change.get("end_time") or None
    if (begin is None or end is None) and change.get("time"):
        parts = [p.strip() for p in str(change["time"]).split("-", 1)]
        begin = begin or (parts[0] or None)
        if len(parts) > 1:
            end = end or (parts[1] or None)
    return begin, end


def compact_change(change: dict[str, Any]) -> dict[str, Any]:
    """Return the attribute representation of one change."""
    begin, end = _begin_end(change)
    return {
        "day": change.get("day"),
        "hours": change.get("hours"),
        "begin_time": begin,
        "end_time": end,
        "subject": change.get("subject")
        or change.get("change_subject")
        or change.get("subject_abbrev"),
        "change_type": change.get("change_type"),
        "display_type": change.get("display_type"),
        "description": _trim(change.get("description"), DESCRIPTION_LIMIT),
        "room": change.get("room_abbrev"),
        "group": change.get("group_abbrev"),
        "is_cancelled": bool(change.get("is_cancelled")),
    }


def summarize(snapshot: dict[str, Any], today: date) -> dict[str, Any]:
    """Return the sensor attributes derived from a snapshot for a given day."""
    changes = [
        compact_change(c)
        for c in (snapshot.get("changes") or [])
        if isinstance(c, dict)
    ]
    changes.sort(key=lambda c: (str(c["day"] or ""), _minutes(c["begin_time"])))

    days: dict[str, dict[str, Any]] = {}
    for change in changes:
        day = str(change["day"] or "")
        counter = days.setdefault(day, {"date": day, "count": 0, "cancelled": 0})
        counter["count"] += 1
        if change["is_cancelled"]:
            counter["cancelled"] += 1

    today_iso = today.isoformat()
    tomorrow_iso = (today + timedelta(days=1)).isoformat()
    return {
        "date_from": snapshot.get("date_from"),
        "date_to": snapshot.get("date_to"),
        "today": days.get(today_iso, {}).get("count", 0),
        "tomorrow": days.get(tomorrow_iso, {}).get("count", 0),
        "total": len(changes),
        "cancelled": sum(1 for c in changes if c["is_cancelled"]),
        "changes": changes[:MAX_CHANGES],
        "days": list(days.values()),
    }


class BakalariSubstitutionsSensor(BakalariEntity, SensorEntity):
    """Suplování of a child: changes today and tomorrow."""

    _attr_icon = "mdi:swap-horizontal"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _unrecorded_attributes = frozenset({"changes", "days"})

    def __init__(
        self, coordinator: BakalariSubstitutionsCoordinator, child: Child
    ) -> None:
        """Initialize the sensor for a specific child."""
        super().__init__(coordinator, child)
        self.coordinator = coordinator
        self._attr_unique_id = f"{coordinator.entry.entry_id}:{child.key}:substitutions"
        self._attr_name = f"Suplování - {child.short_name}"

    def _summary(self) -> dict[str, Any]:
        snapshot = self.coordinator.select_substitutions(self.child.key)
        return summarize(snapshot, dt_util.now().date())

    @property
    def native_value(self) -> int | None:
        """Return changes today and tomorrow, None before the first successful fetch."""
        if not self.coordinator.has_snapshot(self.child.key):
            return None
        summary = self._summary()
        return int(summary["today"]) + int(summary["tomorrow"])

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the window, counters and compact changes for cards and templates."""
        return {
            "child_key": self.child.key,
            **self._summary(),
            "last_sync_ok": bool((self.coordinator.data or {}).get("last_sync_ok")),
        }
