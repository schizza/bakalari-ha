"""Events coordinator for Bakalari.

School events of the child for the school year (``EventList.json()``). A new
event id fires ``bakalari_new_event``; the first fetch after start only seeds
the cache so a restart does not replay the school year as new.

The module also owns the time handling shared by the sensor and the calendar:
an event has one or more ``times`` (occurrences), each parsed here into local,
timezone-aware datetimes.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.util import dt as dt_util

from .api import BakalariClient
from .children import ChildrenIndex
from .const import MODULE_EVENTS
from .coordinator_base import BakalariChildSnapshotCoordinator
from .coordinator_user import BakalariUserCoordinator

_LOGGER = logging.getLogger(__name__)

CONF_SCAN_INTERVAL_EVENTS = "scan_interval_events"
EVENTS_DEFAULT_SCAN_INTERVAL = 21600

EVENT_NEW_EVENT = "bakalari_new_event"

#: Longest description kept in the compact representation.
DESCRIPTION_LIMIT = 300


@dataclass(frozen=True)
class EventOccurrence:
    """One occurrence of an event with local, timezone-aware times."""

    event: dict[str, Any]
    start: datetime
    end: datetime
    whole_day: bool

    def is_upcoming(self, now: datetime) -> bool:
        """Return True when the occurrence has not ended at ``now`` (local).

        A whole-day occurrence counts until the end of its last day.
        """
        if self.whole_day:
            return self.end.date() >= now.date()
        return self.end >= now


def _parse(value: Any) -> datetime | None:
    """Parse an ISO datetime text into a timezone-aware datetime (server offset)."""
    if not isinstance(value, str):
        return None
    parsed = dt_util.parse_datetime(value)
    if parsed is None:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=dt_util.DEFAULT_TIME_ZONE)
    return parsed


def _local_day_bounds(start: datetime, end: datetime) -> tuple[datetime, datetime]:
    """Return local midnight of the first day and 23:59 of the last day.

    Whole-day times carry the school's offset; converting them as instants
    would shift the calendar date when Home Assistant runs in another time
    zone, so the dates are taken from the server's wall clock.
    """
    first = start.date()
    last = end.date()
    if last > first and end.time() == time.min:
        # Midnight of the next day means "until the end of the previous one".
        last -= timedelta(days=1)
    local_start = dt_util.start_of_local_day(first)
    local_end = dt_util.start_of_local_day(last) + timedelta(days=1, minutes=-1)
    return local_start, local_end


def occurrences(event: dict[str, Any]) -> list[EventOccurrence]:
    """Return the occurrences of an event, skipping times that do not parse."""
    result: list[EventOccurrence] = []
    for item in event.get("times") or []:
        if not isinstance(item, dict):
            continue
        start = _parse(item.get("start"))
        if start is None:
            continue
        end = _parse(item.get("end"))
        if end is None or end < start:
            end = start
        whole_day = bool(item.get("whole_day"))
        if whole_day:
            start, end = _local_day_bounds(start, end)
        else:
            start, end = dt_util.as_local(start), dt_util.as_local(end)
        result.append(EventOccurrence(event, start, end, whole_day))
    result.sort(key=lambda occ: occ.start)
    return result


def _trim(value: Any, limit: int) -> str:
    """Return the text cut to ``limit`` characters."""
    text = "" if value is None else str(value).strip()
    if len(text) <= limit:
        return text
    return text[: limit - 3].rstrip() + "..."


def _labels(event: dict[str, Any], keys: tuple[str, str], prefer: str) -> list[str]:
    """Return the labels of the entities under ``keys`` (a field and its sets)."""
    labels: list[str] = []
    for key in keys:
        for item in event.get(key) or []:
            if not isinstance(item, dict):
                continue
            label = str(
                item.get(prefer) or item.get("name") or item.get("abbrev") or ""
            ).strip()
            if label and label not in labels:
                labels.append(label)
    return labels


def event_type_name(event: dict[str, Any]) -> str:
    """Return the name of the event type, abbreviation as fallback."""
    event_type = event.get("event_type")
    if not isinstance(event_type, dict):
        return ""
    return str(event_type.get("name") or event_type.get("abbrev") or "").strip()


def compact_event(occ: EventOccurrence) -> dict[str, Any]:
    """Return the attribute representation of one occurrence."""
    event = occ.event
    return {
        "id": event.get("id"),
        "title": str(event.get("title") or "").strip(),
        "description": _trim(event.get("description"), DESCRIPTION_LIMIT),
        "note": str(event.get("note") or "").strip(),
        "type": event_type_name(event),
        "start": occ.start.isoformat(),
        "end": occ.end.isoformat(),
        "whole_day": occ.whole_day,
        "classes": _labels(event, ("classes", "class_sets"), "abbrev"),
        "teachers": _labels(event, ("teachers", "teacher_sets"), "name"),
        "rooms": _labels(event, ("rooms", "room_sets"), "abbrev"),
    }


class BakalariEventsCoordinator(BakalariChildSnapshotCoordinator):
    """Coordinator fetching the events snapshot per child.

    ``data["events_by_child"]`` maps ``child_key`` to the snapshot.
    """

    module_name = "events"
    required_module = MODULE_EVENTS
    require_module_confirmation = False
    data_key = "events_by_child"
    conf_scan_interval = CONF_SCAN_INTERVAL_EVENTS
    default_scan_interval = EVENTS_DEFAULT_SCAN_INTERVAL

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        children: ChildrenIndex,
        clients: dict[str, BakalariClient],
        user: BakalariUserCoordinator | None = None,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(hass, entry, children, clients, user)
        # Event ids already reported per child, seeded on the first fetch.
        self._seen: dict[str, set[str]] = {}

    async def _fetch_child(self, client: BakalariClient) -> list[dict[str, Any]] | None:
        """Fetch the events snapshot of one child, ``None`` on failure."""
        snapshot = await client.async_get_events()
        if snapshot is None:
            return None
        return snapshot

    def select_events(self, child_key: str | None) -> list[dict[str, Any]]:
        """Return the cached events snapshot of a child (empty when unknown)."""
        snapshot = self.select(child_key)
        return snapshot if snapshot is not None else []

    def upcoming(
        self,
        child_key: str | None,
        now: datetime | None = None,
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        """Return the compact upcoming occurrences of a child, soonest first.

        An event with several times yields one entry per time (same ``id``).
        ``now`` defaults to the current local time.
        """
        at = dt_util.as_local(now) if now is not None else dt_util.now()
        items = [
            occ
            for event in self.select_events(child_key)
            if isinstance(event, dict)
            for occ in occurrences(event)
            if occ.is_upcoming(at)
        ]
        items.sort(key=lambda occ: (occ.start, str(occ.event.get("id") or "")))
        if limit is not None and limit >= 0:
            items = items[:limit]
        return [compact_event(occ) for occ in items]

    def _on_snapshot(
        self,
        child_key: str,
        previous: list[dict[str, Any]] | None,
        snapshot: list[dict[str, Any]],
    ) -> None:
        """Fire ``bakalari_new_event`` for every event id not seen before."""
        events = [e for e in snapshot if isinstance(e, dict) and str(e.get("id") or "")]
        seen = self._seen.get(child_key)
        if seen is None:
            # First fetch after start: remember, do not replay history.
            self._seen[child_key] = {str(e["id"]) for e in events}
            return

        for event in events:
            event_id = str(event["id"])
            if event_id in seen:
                continue
            seen.add(event_id)
            self._fire_new_event(child_key, event)

    @callback
    def _fire_new_event(self, child_key: str, event: dict[str, Any]) -> None:
        """Emit the HA event for a newly observed school event."""
        try:
            self.hass.bus.async_fire(
                EVENT_NEW_EVENT, {"child_key": child_key, "event": event}
            )
        except Exception:  # noqa: BLE001
            _LOGGER.exception(
                "[class=%s module=%s] Failed to fire new event for child_key=%s",
                self.__class__.__name__,
                __name__,
                child_key,
            )
