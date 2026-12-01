"""Unit tests for the absence coordinator (diff, events, fallback)."""

import asyncio
from typing import Any

from homeassistant.helpers import frame as ha_frame
import pytest

from custom_components.bakalari.children import ChildrenIndex
from custom_components.bakalari.const import CONF_CHILDREN
from custom_components.bakalari.coordinator_absence import (
    EVENT_NEW_ABSENCE,
    BakalariAbsenceCoordinator,
)

from .test_coordinator import FakeConfigEntry, FakeHass, _make_child_options


def _day(date: str, **counters: int) -> dict[str, Any]:
    base = {
        "date": date,
        "unsolved": 0,
        "ok": 0,
        "missed": 0,
        "late": 0,
        "soon": 0,
        "school": 0,
        "distance_teaching": 0,
    }
    base.update(counters)
    base["absent"] = base["ok"] + base["missed"] + base["unsolved"]
    return base


def _snapshot(days: list[dict[str, Any]], percentage: float | None = 0.2) -> dict:
    return {
        "percentage_threshold": 0.18,
        "percentage": percentage,
        "over_threshold": None if percentage is None else percentage >= 0.18,
        "has_subjects": percentage is not None,
        "lessons_total": 40 if percentage is not None else None,
        "absences_total": 8 if percentage is not None else None,
        "totals": {"ok": 0, "missed": 0, "unsolved": 0, "absent": 0},
        "days": days,
        "subjects": [],
    }


class FakeAbsenceClient:
    """Fake BakalariClient returning a scripted sequence of snapshots."""

    def __init__(self, snapshots: list[dict[str, Any]]) -> None:
        """Store the snapshots to return, one per call."""
        self.snapshots = list(snapshots)
        self.calls = 0

    async def async_get_absence(self) -> dict[str, Any]:
        """Return the next snapshot; the last one repeats."""
        self.calls += 1
        if len(self.snapshots) > 1:
            return self.snapshots.pop(0)
        return self.snapshots[0]


def _make_coordinator(
    monkeypatch: pytest.MonkeyPatch, snapshots: list[dict[str, Any]]
) -> tuple[BakalariAbsenceCoordinator, FakeHass, str]:
    loop = asyncio.get_event_loop()
    hass = FakeHass(loop)
    ha_frame._hass.hass = hass  # pyright: ignore[]
    monkeypatch.setattr(ha_frame, "report_usage", lambda *a, **k: None)
    entry = FakeConfigEntry(
        entry_id="entry-abs",
        options={CONF_CHILDREN: {"c1": _make_child_options("srv", "u1")}},
    )
    children = ChildrenIndex.from_entry(entry)
    child_key = children.children[0].key
    clients = {child_key: FakeAbsenceClient(snapshots)}
    coord = BakalariAbsenceCoordinator(hass, entry, children, clients)  # pyright: ignore[]
    return coord, hass, child_key


@pytest.mark.asyncio
async def test_first_fetch_seeds_without_events(monkeypatch: pytest.MonkeyPatch):
    """The first fetch stores the snapshot and does not replay history as new."""
    snap = _snapshot([_day("2024-03-04", ok=5), _day("2024-03-05", missed=1)])
    coord, hass, ck = _make_coordinator(monkeypatch, [snap])

    data = await coord._async_update_data()

    assert data["absence_by_child"][ck] is snap
    assert data["last_sync_ok"] is True
    assert hass.bus.events == []
    coord.data = data
    assert coord.select_absence(ck)["percentage"] == 0.2
    assert coord.select_absence(None)["percentage"] == 0.2
    assert coord.select_absence("unknown") == {}


@pytest.mark.asyncio
async def test_changed_days_fire_events(monkeypatch: pytest.MonkeyPatch):
    """A new day with absence or a changed counter fires one event per day."""
    first = _snapshot([_day("2024-03-04", ok=5)])
    second = _snapshot(
        [
            _day("2024-03-04", ok=5, late=1),  # changed counter
            _day("2024-03-05", missed=2),  # new day with absence
            _day("2024-03-06"),  # new day, no absence: silent
        ]
    )
    coord, hass, ck = _make_coordinator(monkeypatch, [first, second])

    coord.data = await coord._async_update_data()
    assert hass.bus.events == []

    coord.data = await coord._async_update_data()

    fired = sorted(hass.bus.events, key=lambda e: e[1]["day"]["date"])
    assert [e[0] for e in fired] == [EVENT_NEW_ABSENCE, EVENT_NEW_ABSENCE]
    changed, new = (e[1] for e in fired)
    assert changed["child_key"] == ck
    assert changed["day"]["date"] == "2024-03-04"
    assert changed["day"]["late"] == 1
    assert changed["previous"]["ok"] == 5
    assert changed["previous"]["late"] == 0
    assert new["day"]["date"] == "2024-03-05"
    assert new["previous"] is None

    # Unchanged snapshot: nothing new.
    hass.bus.events.clear()
    coord.data = await coord._async_update_data()
    assert hass.bus.events == []


@pytest.mark.asyncio
async def test_empty_result_keeps_previous_snapshot(monkeypatch: pytest.MonkeyPatch):
    """A failed fetch (empty dict) keeps the last good snapshot and flags the sync."""
    good = _snapshot([_day("2024-03-04", ok=5)])
    coord, hass, ck = _make_coordinator(monkeypatch, [good, {}])

    coord.data = await coord._async_update_data()
    coord.data = await coord._async_update_data()

    assert coord.data["absence_by_child"][ck] is good
    assert coord.data["last_sync_ok"] is False
    assert hass.bus.events == []


@pytest.mark.asyncio
async def test_empty_result_without_history_yields_no_snapshot(
    monkeypatch: pytest.MonkeyPatch,
):
    """Without a previous snapshot a failed fetch leaves the child out."""
    coord, _hass, ck = _make_coordinator(monkeypatch, [{}])

    data = await coord._async_update_data()

    assert ck not in data["absence_by_child"]
    assert data["last_sync_ok"] is False
    coord.data = data
    assert coord.select_absence(ck) == {}
