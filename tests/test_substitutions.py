"""Substitutions: coordinator diffing, sensor summary and the end-to-end entity."""

from __future__ import annotations

import asyncio
from datetime import date, timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import Event, HomeAssistant
from homeassistant.helpers import frame as ha_frame
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.bakalari.children import ChildrenIndex
from custom_components.bakalari.const import (
    CONF_ACCESS_TOKEN,
    CONF_CHILDREN,
    CONF_CREDENTIALS,
    CONF_REFRESH_TOKEN,
    DOMAIN,
)
from custom_components.bakalari.coordinator_substitutions import (
    EVENT_NEW_SUBSTITUTION,
    BakalariSubstitutionsCoordinator,
    change_key,
)
from custom_components.bakalari.sensor_substitutions import (
    MAX_CHANGES,
    compact_change,
    summarize,
)
from tests import fakes

from .test_coordinator import FakeConfigEntry, FakeHass, _make_child_options

# ---------------------------------------------------------------------------
# Unit level: coordinator
# ---------------------------------------------------------------------------


def _change(day: str, hours: str, change_type: str, **extra: Any) -> dict[str, Any]:
    """One change as the library's ``Substitution.as_dict()`` returns it."""
    base: dict[str, Any] = {
        "day": day,
        "change_subject": None,
        "hours": hours,
        "change_type": change_type,
        "description": None,
        "time": None,
        "type_abbrev": None,
        "type_name": None,
        "display_type": None,
        "begin_time": None,
        "end_time": None,
        "subject_abbrev": None,
        "class_abbrev": None,
        "group_abbrev": None,
        "room_abbrev": None,
        "subject": None,
        "is_cancelled": change_type.casefold() in {"canceled", "cancelled", "removed"},
    }
    base.update(extra)
    base["subject"] = base["change_subject"] or base["subject_abbrev"]
    return base


def _snapshot(changes: list[dict[str, Any]]) -> dict[str, Any]:
    return {"date_from": "2026-03-09", "date_to": "2026-03-23", "changes": changes}


class FakeSubstitutionsClient:
    """Fake BakalariClient returning a scripted sequence of snapshots."""

    def __init__(self, snapshots: list[dict[str, Any]]) -> None:
        """Store the snapshots to return, one per call; the last one repeats."""
        self.snapshots = list(snapshots)

    async def async_get_substitutions(self) -> dict[str, Any]:
        """Return the next snapshot."""
        if len(self.snapshots) > 1:
            return self.snapshots.pop(0)
        return self.snapshots[0]


def _make_coordinator(
    monkeypatch: pytest.MonkeyPatch, snapshots: list[dict[str, Any]]
) -> tuple[BakalariSubstitutionsCoordinator, FakeHass, str]:
    loop = asyncio.get_event_loop()
    hass = FakeHass(loop)
    ha_frame._hass.hass = hass  # pyright: ignore[]
    monkeypatch.setattr(ha_frame, "report_usage", lambda *a, **k: None)
    entry = FakeConfigEntry(
        entry_id="entry-sub",
        options={CONF_CHILDREN: {"c1": _make_child_options("srv", "u1")}},
    )
    children = ChildrenIndex.from_entry(entry)
    child_key = children.children[0].key
    clients = {child_key: FakeSubstitutionsClient(snapshots)}
    coord = BakalariSubstitutionsCoordinator(hass, entry, children, clients)  # pyright: ignore[]
    return coord, hass, child_key


async def test_first_fetch_seeds_without_events(monkeypatch: pytest.MonkeyPatch):
    """The first fetch stores the raw snapshot and does not replay the window."""
    snap = _snapshot(
        [
            _change("2026-03-10", "1. hod", "Removed"),
            _change("2026-03-11", "2. hod", "Substitution", change_subject="M"),
        ]
    )
    coord, hass, ck = _make_coordinator(monkeypatch, [snap])

    coord.data = await coord._async_update_data()

    assert coord.data["substitutions_by_child"][ck] is snap
    assert coord.data["last_sync_ok"] is True
    assert hass.bus.events == []
    # The WebSocket command gets the raw snapshot back.
    assert coord.select_substitutions(ck) is snap
    assert coord.select_substitutions(None) is snap
    assert coord.select_substitutions("unknown") == {}


async def test_new_change_fires_event_once(monkeypatch: pytest.MonkeyPatch):
    """A change not seen before fires one event; known ones never fire again."""
    known = _change("2026-03-10", "1. hod", "Removed", description="Vyjmuto")
    new = _change(
        "2026-03-12",
        "5. hod",
        "RoomChanged",
        description="Změna místnosti: U5",
        subject_abbrev="Aj",
    )
    first = _snapshot([known])
    second = _snapshot([known, new])
    third = _snapshot([new])  # the known one dropped out of the window
    fourth = _snapshot([known, new])  # and came back: still not new
    coord, hass, ck = _make_coordinator(monkeypatch, [first, second, third, fourth])

    coord.data = await coord._async_update_data()
    assert hass.bus.events == []

    coord.data = await coord._async_update_data()
    assert hass.bus.events == [
        (EVENT_NEW_SUBSTITUTION, {"child_key": ck, "change": new})
    ]

    hass.bus.events.clear()
    coord.data = await coord._async_update_data()
    coord.data = await coord._async_update_data()
    assert hass.bus.events == []


async def test_failed_fetch_keeps_previous_snapshot(monkeypatch: pytest.MonkeyPatch):
    """An empty result keeps the last good snapshot and flags the sync."""
    good = _snapshot([_change("2026-03-10", "1. hod", "Removed")])
    coord, hass, ck = _make_coordinator(monkeypatch, [good, {}])

    coord.data = await coord._async_update_data()
    coord.data = await coord._async_update_data()

    assert coord.data["substitutions_by_child"][ck] is good
    assert coord.data["last_sync_ok"] is False
    assert hass.bus.events == []


def test_change_key_is_stable_and_specific():
    """The identity covers day, hours, type, subject and description only."""
    a = _change("2026-03-10", "1. hod", "Removed", description="x", room_abbrev="U1")
    b = _change("2026-03-10", "1. hod", "Removed", description="x", room_abbrev="U2")
    c = _change("2026-03-10", "1. hod", "Removed", description="y")
    assert (
        change_key(a) == change_key(b) == ("2026-03-10", "1. hod", "Removed", "", "x")
    )
    assert change_key(a) != change_key(c)


# ---------------------------------------------------------------------------
# Unit level: sensor summary
# ---------------------------------------------------------------------------


def test_compact_change_falls_back_to_time_range_and_trims():
    """Begin/end come from ``time`` when the server omits them; text is cut."""
    raw = _change(
        "2026-03-13",
        "3. - 4. hod",
        "Canceled",
        description="p" * 250,
        time="10:00 - 11:40",
        change_subject="Fy",
        group_abbrev="A1",
        room_abbrev="F2",
        display_type="Canceled",
    )
    compact = compact_change(raw)
    assert compact == {
        "day": "2026-03-13",
        "hours": "3. - 4. hod",
        "begin_time": "10:00",
        "end_time": "11:40",
        "subject": "Fy",
        "change_type": "Canceled",
        "display_type": "Canceled",
        "description": "p" * 197 + "...",
        "room": "F2",
        "group": "A1",
        "is_cancelled": True,
    }
    assert len(compact["description"]) == 200


def test_summarize_counts_and_sorts():
    """Counts today/tomorrow, days and cancelled; sorts by day then clock time."""
    snap = _snapshot(
        [
            _change("2026-03-13", "3. hod", "Canceled", time="10:00 - 10:45"),
            _change(
                "2026-03-13", "1. hod", "Added", begin_time="8:00", end_time="8:45"
            ),
            _change("2026-03-11", "5. hod", "RoomChanged", begin_time="11:50"),
            _change("2026-03-10", "2. hod", "Substitution", begin_time="8:55"),
            _change("2026-03-10", "1. hod", "Removed", time="8:00 - 8:45"),
            _change("2026-03-10", "?", "Absence"),  # no time: sorts last in its day
        ]
    )
    summary = summarize(snap, date(2026, 3, 10))

    assert summary["date_from"] == "2026-03-09"
    assert summary["date_to"] == "2026-03-23"
    assert summary["today"] == 3
    assert summary["tomorrow"] == 1
    assert summary["total"] == 6
    assert summary["cancelled"] == 2
    assert [(c["day"], c["hours"]) for c in summary["changes"]] == [
        ("2026-03-10", "1. hod"),
        ("2026-03-10", "2. hod"),
        ("2026-03-10", "?"),
        ("2026-03-11", "5. hod"),
        ("2026-03-13", "1. hod"),
        ("2026-03-13", "3. hod"),
    ]
    assert summary["days"] == [
        {"date": "2026-03-10", "count": 3, "cancelled": 1},
        {"date": "2026-03-11", "count": 1, "cancelled": 0},
        {"date": "2026-03-13", "count": 2, "cancelled": 1},
    ]


def test_summarize_empty_and_capped():
    """An empty snapshot yields zeros; a huge window is capped in ``changes``."""
    empty = summarize({}, date(2026, 3, 10))
    assert empty["today"] == 0
    assert empty["total"] == 0
    assert empty["changes"] == []
    assert empty["days"] == []

    many = _snapshot(
        [
            _change(f"2026-03-{10 + i // 10:02d}", f"{i % 10}. hod", "Substitution")
            for i in range(MAX_CHANGES + 20)
        ]
    )
    capped = summarize(many, date(2026, 3, 10))
    assert capped["total"] == MAX_CHANGES + 20
    assert len(capped["changes"]) == MAX_CHANGES
    assert capped["changes"][-1]["day"] <= "2026-03-17"


# ---------------------------------------------------------------------------
# End to end through a config entry
# ---------------------------------------------------------------------------

CHILD = {
    "user_id": "child",
    "username": "user",
    "server": "https://example.com",
    "name": "Matyas",
    "surname": "Svoboda",
    "school": "School",
}
CHILD_KEY = "https://example.com|child"


def _server_change(
    day: str,
    hours: str,
    change_type: str,
    description: str,
    time_range: str,
    *,
    subject: str | None = None,
    lesson: dict[str, Any] | None = None,
    with_times: bool = True,
) -> dict[str, Any]:
    """One change shaped like the real ``/api/3/substitutions`` payload."""
    begin, end = (p.strip() for p in time_range.split("-", 1))
    item: dict[str, Any] = {
        "ChangeSubject": subject,
        "Day": f"{day}T00:00:00+01:00",
        "Hours": hours,
        "ChangeType": change_type,
        "Description": description,
        "Time": time_range,
        "TypeAbbrev": None,
        "TypeName": None,
        "ChangeDisplayType": change_type,
    }
    if with_times:
        item["BeginTime"] = begin
        item["EndTime"] = end
    if lesson is not None:
        item["ChangeLessonInfo"] = lesson
    return item


def _server_payload(extra: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {
        "From": "2026-03-09T00:00:00+01:00",
        "To": "2026-03-23T00:00:00+01:00",
        "Changes": [
            _server_change(
                "2026-03-10",
                "2. hod",
                "Substitution",
                "Suplování: Nováková (M)",
                "8:55 - 9:40",
                subject="M",
                lesson={
                    "SubjectAbbrev": "M",
                    "ClassAbbrev": "6.B",
                    "GroupAbbrev": None,
                    "RoomAbbrev": "U12",
                },
            ),
            _server_change(
                "2026-03-10", "1. hod", "Removed", "Vyjmuto z rozvrhu", "8:00 - 8:45"
            ),
            _server_change(
                "2026-03-11",
                "5. hod",
                "RoomChanged",
                "Změna místnosti: U5",
                "11:50 - 12:35",
                lesson={"SubjectAbbrev": "Aj", "GroupAbbrev": "A1", "RoomAbbrev": "U5"},
            ),
            _server_change(
                "2026-03-13",
                "3. - 4. hod",
                "Canceled",
                "přednáška",
                "10:00 - 11:40",
                with_times=False,
            ),
            *(extra or []),
        ],
    }


@pytest.fixture
def entry(hass: HomeAssistant) -> MockConfigEntry:
    """One child with tokens."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        data={
            CONF_CREDENTIALS: {
                "child": {CONF_ACCESS_TOKEN: "a", CONF_REFRESH_TOKEN: "r"}
            }
        },
        options={CONF_CHILDREN: {"child": dict(CHILD)}, "scan_interval": 900},
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
async def prague_tuesday(freezer: FrozenDateTimeFactory, hass: HomeAssistant) -> None:
    """Freeze the clock at Tuesday 2026-03-10 08:00 in Prague."""
    await hass.config.async_set_time_zone("Europe/Prague")
    freezer.move_to("2026-03-10T07:00:00+00:00")


def _entity_id(hass: HomeAssistant) -> str:
    ids = [
        s.entity_id
        for s in hass.states.async_all("sensor")
        if s.entity_id.endswith("suplovani_matyas")
    ]
    assert len(ids) == 1, [s.entity_id for s in hass.states.async_all()]
    return ids[0]


@pytest.mark.usefixtures("enable_custom_integrations", "fake_api", "prague_tuesday")
async def test_sensor_state_and_attributes(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """The sensor counts today and tomorrow and exposes the compact window."""
    fakes.PAYLOADS["substitutions"] = _server_payload()

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get(_entity_id(hass))
    assert state is not None
    assert state.state == "3"
    assert state.attributes["friendly_name"].endswith("Suplování - Matyas")
    assert state.attributes["icon"] == "mdi:swap-horizontal"

    attrs = state.attributes
    assert attrs["child_key"] == CHILD_KEY
    assert attrs["date_from"] == "2026-03-09"
    assert attrs["date_to"] == "2026-03-23"
    assert attrs["today"] == 2
    assert attrs["tomorrow"] == 1
    assert attrs["total"] == 4
    assert attrs["cancelled"] == 2
    assert attrs["last_sync_ok"] is True
    assert attrs["days"] == [
        {"date": "2026-03-10", "count": 2, "cancelled": 1},
        {"date": "2026-03-11", "count": 1, "cancelled": 0},
        {"date": "2026-03-13", "count": 1, "cancelled": 1},
    ]
    assert attrs["changes"] == [
        {
            "day": "2026-03-10",
            "hours": "1. hod",
            "begin_time": "8:00",
            "end_time": "8:45",
            "subject": None,
            "change_type": "Removed",
            "display_type": "Removed",
            "description": "Vyjmuto z rozvrhu",
            "room": None,
            "group": None,
            "is_cancelled": True,
        },
        {
            "day": "2026-03-10",
            "hours": "2. hod",
            "begin_time": "8:55",
            "end_time": "9:40",
            "subject": "M",
            "change_type": "Substitution",
            "display_type": "Substitution",
            "description": "Suplování: Nováková (M)",
            "room": "U12",
            "group": None,
            "is_cancelled": False,
        },
        {
            "day": "2026-03-11",
            "hours": "5. hod",
            "begin_time": "11:50",
            "end_time": "12:35",
            "subject": "Aj",
            "change_type": "RoomChanged",
            "display_type": "RoomChanged",
            "description": "Změna místnosti: U5",
            "room": "U5",
            "group": "A1",
            "is_cancelled": False,
        },
        {
            "day": "2026-03-13",
            "hours": "3. - 4. hod",
            "begin_time": "10:00",
            "end_time": "11:40",
            "subject": None,
            "change_type": "Canceled",
            "display_type": "Canceled",
            "description": "přednáška",
            "room": None,
            "group": None,
            "is_cancelled": True,
        },
    ]

    # The WebSocket command keeps serving the raw library snapshot.
    raw = hass.data[DOMAIN][entry.entry_id]["substitutions"].select_substitutions(
        CHILD_KEY
    )
    assert raw["date_from"] == "2026-03-09"
    assert len(raw["changes"]) == 4
    assert raw["changes"][0]["change_type"] == "Substitution"
    assert raw["changes"][0]["room_abbrev"] == "U12"


@pytest.mark.usefixtures("enable_custom_integrations", "fake_api", "prague_tuesday")
async def test_new_change_fires_event_on_scheduled_refresh(
    hass: HomeAssistant, entry: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """A change appearing on the next poll fires bakalari_new_substitution."""
    fakes.PAYLOADS["substitutions"] = _server_payload()
    events: list[Event] = []
    hass.bus.async_listen(EVENT_NEW_SUBSTITUTION, events.append)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert events == []

    # The school cancels a lesson tomorrow.
    fakes.PAYLOADS["substitutions"] = _server_payload(
        [
            _server_change(
                "2026-03-11", "1. hod", "Canceled", "ředitelské volno", "8:00 - 8:45"
            )
        ]
    )
    freezer.tick(timedelta(minutes=70))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()

    assert len(events) == 1
    data = events[0].data
    assert data["child_key"] == CHILD_KEY
    assert data["change"]["day"] == "2026-03-11"
    assert data["change"]["change_type"] == "Canceled"
    assert data["change"]["description"] == "ředitelské volno"
    assert data["change"]["is_cancelled"] is True

    state = hass.states.get(_entity_id(hass))
    assert state is not None
    assert state.state == "4"
    assert state.attributes["tomorrow"] == 2

    # The same data again on the manual refresh service: nothing new.
    await hass.services.async_call(DOMAIN, "refresh_substitutions", {}, blocking=True)
    await hass.async_block_till_done()
    assert len(events) == 1
