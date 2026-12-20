"""School events: coordinator diffing, upcoming logic and the end-to-end sensor."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import Event, HomeAssistant
from homeassistant.helpers import frame as ha_frame
from homeassistant.util import dt as dt_util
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
from custom_components.bakalari.coordinator_events import (
    EVENT_NEW_EVENT,
    BakalariEventsCoordinator,
    compact_event,
    occurrences,
)
from tests import fakes

from .test_coordinator import FakeConfigEntry, FakeHass, _make_child_options

PRAGUE = ZoneInfo("Europe/Prague")


@pytest.fixture
def prague_default_tz() -> Iterator[None]:
    """Run the unit tests with Prague as Home Assistant's local time zone."""
    saved = dt_util.DEFAULT_TIME_ZONE
    dt_util.set_default_time_zone(PRAGUE)
    yield
    dt_util.set_default_time_zone(saved)


# ---------------------------------------------------------------------------
# Unit level: parsing and compact representation
# ---------------------------------------------------------------------------


def _time(start: str, end: str, whole_day: bool = False) -> dict[str, Any]:
    return {"start": start, "end": end, "whole_day": whole_day}


def _event(event_id: str, title: str, times: list[Any], **extra: Any):
    """One event as the library's ``Event.as_dict()`` returns it."""
    base: dict[str, Any] = {
        "id": event_id,
        "title": title,
        "description": "",
        "note": "",
        "times": times,
        "event_type": {"id": "SA", "abbrev": "škol", "name": "školní akce"},
        "classes": [{"id": "XS", "abbrev": "6.B", "name": "6. B"}],
        "class_sets": [],
        "teachers": [{"id": "U12", "abbrev": "Ha", "name": "Hanák Petr"}],
        "teacher_sets": [],
        "rooms": [{"id": "SR", "abbrev": "1a", "name": ""}],
        "room_sets": [],
        "students": [],
        "date_changed": None,
        "start": times[0]["start"] if times else None,
        "end": times[-1]["end"] if times else None,
        "whole_day": bool(times) and all(t["whole_day"] for t in times),
    }
    base.update(extra)
    return base


@pytest.mark.usefixtures("prague_default_tz")
def test_occurrences_parse_sort_and_skip_garbage():
    """Times become local aware datetimes; invalid ones are skipped."""
    event = _event(
        "E1",
        "Výlet",
        [
            _time("2026-03-12T08:00:00+01:00", "2026-03-12T07:00:00+01:00"),
            _time("2026-03-11T00:00:00+01:00", "2026-03-11T23:59:00+01:00", True),
            {"start": "garbage", "end": "2026-03-11T10:00:00+01:00"},
            "not a dict",
            _time("2026-03-13T00:00:00+01:00", "2026-03-14T00:00:00+01:00", True),
        ],
    )
    occs = occurrences(event)

    assert [o.start.isoformat() for o in occs] == [
        "2026-03-11T00:00:00+01:00",
        "2026-03-12T08:00:00+01:00",
        "2026-03-13T00:00:00+01:00",
    ]
    # end before start collapses to the start
    assert occs[1].end == occs[1].start
    # a whole-day span ending at midnight ends on the previous day
    assert occs[2].end.isoformat() == "2026-03-13T23:59:00+01:00"
    assert [o.whole_day for o in occs] == [True, False, True]
    assert all(o.start.tzinfo == PRAGUE for o in occs)
    assert occurrences({"times": None}) == []


def test_whole_day_dates_do_not_shift_with_the_local_time_zone():
    """A whole-day occurrence keeps its calendar dates when HA runs in UTC."""
    event = _event(
        "E1",
        "Prázdniny",
        [
            _time("2026-03-10T00:00:00+01:00", "2026-03-10T23:59:00+01:00", True),
            _time("2026-03-12T00:00:00+01:00", "2026-03-14T00:00:00+01:00", True),
            _time("2026-03-11T08:00:00+01:00", "2026-03-11T09:00:00+01:00"),
        ],
    )
    saved = dt_util.DEFAULT_TIME_ZONE
    dt_util.set_default_time_zone(dt_util.UTC)
    try:
        occs = occurrences(event)
    finally:
        dt_util.set_default_time_zone(saved)

    single, timed, span = occs
    assert single.start.isoformat() == "2026-03-10T00:00:00+00:00"
    assert single.end.isoformat() == "2026-03-10T23:59:00+00:00"
    assert (span.start.date(), span.end.date()) == (
        date(2026, 3, 12),
        date(2026, 3, 13),
    )
    # timed occurrences are still converted as instants
    assert timed.start.isoformat() == "2026-03-11T07:00:00+00:00"


@pytest.mark.usefixtures("prague_default_tz")
def test_compact_event_shape_and_trimming():
    """The compact dict has the documented keys, labels and a cut description."""
    event = _event(
        "E2",
        "  Divadlo ",
        [_time("2026-03-12T08:00:00+01:00", "2026-03-12T10:45:00+01:00")],
        description="d" * 400,
        note="Vstupné 120 Kč",
        class_sets=[{"id": "S1", "abbrev": "2. stupeň", "name": "2. stupeň"}],
        teacher_sets=[{"id": "T1", "abbrev": "", "name": "Hanák Petr"}],
        rooms=[{"id": "", "abbrev": "", "name": ""}],
        room_sets=[{"id": "R1", "abbrev": "", "name": "Aula"}],
    )
    (occ,) = occurrences(event)
    compact = compact_event(occ)

    assert compact == {
        "id": "E2",
        "title": "Divadlo",
        "description": "d" * 297 + "...",
        "note": "Vstupné 120 Kč",
        "type": "školní akce",
        "start": "2026-03-12T08:00:00+01:00",
        "end": "2026-03-12T10:45:00+01:00",
        "whole_day": False,
        "classes": ["6.B", "2. stupeň"],
        "teachers": ["Hanák Petr"],
        "rooms": ["Aula"],
    }
    assert len(compact["description"]) == 300


# ---------------------------------------------------------------------------
# Unit level: coordinator
# ---------------------------------------------------------------------------


class FakeEventsClient:
    """Fake BakalariClient returning a scripted sequence of snapshots."""

    def __init__(self, snapshots: list[list[dict[str, Any]] | None]) -> None:
        """Store the snapshots to return, one per call; the last one repeats."""
        self.snapshots = list(snapshots)

    async def async_get_events(self) -> list[dict[str, Any]] | None:
        """Return the next snapshot."""
        if len(self.snapshots) > 1:
            return self.snapshots.pop(0)
        return self.snapshots[0]


def _make_coordinator(
    monkeypatch: pytest.MonkeyPatch, snapshots: list[list[dict[str, Any]] | None]
) -> tuple[BakalariEventsCoordinator, FakeHass, str]:
    loop = asyncio.get_event_loop()
    hass = FakeHass(loop)
    ha_frame._hass.hass = hass  # pyright: ignore[]
    monkeypatch.setattr(ha_frame, "report_usage", lambda *a, **k: None)
    entry = FakeConfigEntry(
        entry_id="entry-ev",
        options={CONF_CHILDREN: {"c1": _make_child_options("srv", "u1")}},
    )
    children = ChildrenIndex.from_entry(entry)
    child_key = children.children[0].key
    clients = {child_key: FakeEventsClient(snapshots)}
    coord = BakalariEventsCoordinator(hass, entry, children, clients)  # pyright: ignore[]
    return coord, hass, child_key


def _school_year() -> list[dict[str, Any]]:
    return [
        _event(
            "PAST",
            "Zahájení",
            [_time("2026-02-02T00:00:00+01:00", "2026-02-02T23:59:00+01:00", True)],
        ),
        _event(
            "TODAY",
            "Projektový den",
            [_time("2026-03-10T00:00:00+01:00", "2026-03-10T23:59:00+01:00", True)],
        ),
        _event(
            "TWICE",
            "Plavání",
            [
                _time("2026-03-10T07:00:00+01:00", "2026-03-10T07:45:00+01:00"),
                _time("2026-03-12T08:00:00+01:00", "2026-03-12T10:45:00+01:00"),
            ],
        ),
        _event(
            "TRIP",
            "Výlet",
            [_time("2026-03-11T08:00:00+01:00", "2026-03-11T16:00:00+01:00")],
        ),
        _event("NOTIME", "Bez termínu", []),
    ]


async def test_first_fetch_seeds_without_events(monkeypatch: pytest.MonkeyPatch):
    """The first fetch stores the raw list and does not replay the school year."""
    snap = _school_year()
    coord, hass, ck = _make_coordinator(monkeypatch, [snap])

    coord.data = await coord._async_update_data()

    assert coord.data["events_by_child"][ck] is snap
    assert coord.data["last_sync_ok"] is True
    assert hass.bus.events == []
    assert coord.select_events(ck) is snap
    assert coord.select_events(None) is snap
    assert coord.select_events("unknown") == []


async def test_new_event_id_fires_once(monkeypatch: pytest.MonkeyPatch):
    """A new id fires bakalari_new_event once; edits of known events do not."""
    first = _school_year()
    new = _event(
        "NEW",
        "Fotografování",
        [_time("2026-03-20T08:00:00+01:00", "2026-03-20T09:00:00+01:00")],
    )
    edited = {**first[3], "title": "Výlet (změna)"}
    second = [*first[:3], edited, new]
    coord, hass, ck = _make_coordinator(monkeypatch, [first, second])

    coord.data = await coord._async_update_data()
    coord.data = await coord._async_update_data()

    assert hass.bus.events == [(EVENT_NEW_EVENT, {"child_key": ck, "event": new})]

    hass.bus.events.clear()
    coord.data = await coord._async_update_data()
    assert hass.bus.events == []


async def test_failed_fetch_keeps_previous_snapshot(monkeypatch: pytest.MonkeyPatch):
    """``None`` from the client keeps the last good snapshot and flags the sync."""
    good = _school_year()
    coord, hass, ck = _make_coordinator(monkeypatch, [good, None])

    coord.data = await coord._async_update_data()
    coord.data = await coord._async_update_data()

    assert coord.data["events_by_child"][ck] is good
    assert coord.data["last_sync_ok"] is False
    assert hass.bus.events == []


@pytest.mark.usefixtures("prague_default_tz")
async def test_upcoming_expands_times_and_honours_whole_days(
    monkeypatch: pytest.MonkeyPatch,
):
    """Upcoming keeps running and future occurrences, one entry per time."""
    coord, _hass, ck = _make_coordinator(monkeypatch, [_school_year()])
    coord.data = await coord._async_update_data()

    morning = datetime(2026, 3, 10, 8, 0, tzinfo=PRAGUE)
    assert [(e["id"], e["start"]) for e in coord.upcoming(ck, now=morning)] == [
        ("TODAY", "2026-03-10T00:00:00+01:00"),
        ("TRIP", "2026-03-11T08:00:00+01:00"),
        ("TWICE", "2026-03-12T08:00:00+01:00"),
    ]

    # In the last minute of the day the whole-day event still counts.
    late = datetime(2026, 3, 10, 23, 59, 30, tzinfo=PRAGUE)
    assert [e["id"] for e in coord.upcoming(ck, now=late)] == ["TODAY", "TRIP", "TWICE"]

    # A minute past midnight it is gone; a naive ``now`` is read as local time.
    assert [e["id"] for e in coord.upcoming(ck, now=datetime(2026, 3, 11, 0, 1))] == [
        "TRIP",
        "TWICE",
    ]

    # Before the first swimming lesson both times of the event are listed.
    early = datetime(2026, 3, 10, 6, 0, tzinfo=PRAGUE)
    ids = [e["id"] for e in coord.upcoming(ck, now=early)]
    assert ids == ["TODAY", "TWICE", "TRIP", "TWICE"]
    assert [e["id"] for e in coord.upcoming(ck, now=early, limit=2)] == [
        "TODAY",
        "TWICE",
    ]

    assert coord.upcoming(ck, now=datetime(2027, 1, 1, tzinfo=PRAGUE)) == []
    assert coord.upcoming("unknown", now=morning) == []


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


def _server_event(
    event_id: str,
    title: str,
    times: list[tuple[bool, str, str]],
    *,
    description: str = "",
    note: str | None = None,
    rooms: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """One event shaped like the real ``/api/3/events/my`` payload."""
    return {
        "Id": event_id,
        "Title": title,
        "Description": description,
        "Times": [
            {"WholeDay": whole, "StartTime": start, "EndTime": end}
            for whole, start, end in times
        ],
        "EventType": {"Id": "SA", "Abbrev": "škol", "Name": "školní akce"},
        "Classes": [{"Id": "XS", "Abbrev": "6.B", "Name": "6. B (celá třída)"}],
        "ClassSets": [],
        "Teachers": [{"Id": "U  12", "Abbrev": "Ha", "Name": "Hanák Petr"}],
        "TeacherSets": [],
        "Rooms": rooms
        if rooms is not None
        else [{"Id": "SR", "Abbrev": "1a", "Name": ""}],
        "RoomSets": [],
        "Students": [{"Id": "GQ1DS", "Abbrev": "", "Name": "Svoboda Matyáš"}],
        "Note": note,
        "DateChanged": "2026-02-28T10:30:00+01:00",
    }


def server_payload(extra: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """School year with a past event, a whole-day one today and a two-part one."""
    return {
        "Events": [
            _server_event(
                "PAST",
                "Zahájení školního roku",
                [(True, "2025-09-01T00:00:00+02:00", "2025-09-01T23:59:00+02:00")],
            ),
            _server_event(
                "TODAY",
                "Projektový den",
                [(True, "2026-03-10T00:00:00+01:00", "2026-03-10T23:59:00+01:00")],
                description="Celodenní projekt o vodě.",
                note="Svačinu s sebou",
                rooms=[],
            ),
            _server_event(
                "TWICE",
                "Plavání",
                [
                    (False, "2026-03-10T07:00:00+01:00", "2026-03-10T07:45:00+01:00"),
                    (False, "2026-03-12T08:00:00+01:00", "2026-03-12T10:45:00+01:00"),
                ],
                rooms=[{"Id": "BAZ", "Abbrev": "bazén", "Name": "Městský bazén"}],
            ),
            *(extra or []),
        ]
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
        if s.entity_id.endswith("akce_matyas")
    ]
    assert len(ids) == 1, [s.entity_id for s in hass.states.async_all()]
    return ids[0]


@pytest.mark.usefixtures("enable_custom_integrations", "fake_api", "prague_tuesday")
async def test_sensor_state_and_attributes(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """The sensor counts upcoming occurrences and exposes the nearest one."""
    fakes.PAYLOADS["events"] = server_payload()

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get(_entity_id(hass))
    assert state is not None
    # Today's whole-day event and the second swimming lesson; the 07:00 one is over.
    assert state.state == "2"
    assert state.attributes["friendly_name"].endswith("Akce - Matyas")
    assert state.attributes["icon"] == "mdi:calendar-star"

    attrs = state.attributes
    assert attrs["child_key"] == CHILD_KEY
    assert attrs["upcoming_count"] == 2
    assert attrs["last_sync_ok"] is True
    assert attrs["next"] == {
        "id": "TODAY",
        "title": "Projektový den",
        "description": "Celodenní projekt o vodě.",
        "note": "Svačinu s sebou",
        "type": "školní akce",
        "start": "2026-03-10T00:00:00+01:00",
        "end": "2026-03-10T23:59:00+01:00",
        "whole_day": True,
        "classes": ["6.B"],
        "teachers": ["Hanák Petr"],
        "rooms": [],
    }
    assert attrs["events"][0] == attrs["next"]
    assert attrs["events"][1] == {
        "id": "TWICE",
        "title": "Plavání",
        "description": "",
        "note": "",
        "type": "školní akce",
        "start": "2026-03-12T08:00:00+01:00",
        "end": "2026-03-12T10:45:00+01:00",
        "whole_day": False,
        "classes": ["6.B"],
        "teachers": ["Hanák Petr"],
        "rooms": ["bazén"],
    }

    # The WebSocket command keeps serving the raw library snapshot.
    raw = hass.data[DOMAIN][entry.entry_id]["events"].select_events(CHILD_KEY)
    assert [e["id"] for e in raw] == ["PAST", "TODAY", "TWICE"]
    assert raw[2]["times"][1]["start"] == "2026-03-12T08:00:00+01:00"


@pytest.mark.usefixtures("enable_custom_integrations", "fake_api", "prague_tuesday")
async def test_new_event_fires_on_scheduled_refresh(
    hass: HomeAssistant, entry: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """An event appearing on the next poll fires bakalari_new_event."""
    fakes.PAYLOADS["events"] = server_payload()
    events: list[Event] = []
    hass.bus.async_listen(EVENT_NEW_EVENT, events.append)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert events == []

    fakes.PAYLOADS["events"] = server_payload(
        [
            _server_event(
                "NEW",
                "Fotografování tříd",
                [(False, "2026-03-20T08:00:00+01:00", "2026-03-20T09:00:00+01:00")],
            )
        ]
    )
    freezer.tick(timedelta(hours=7))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()

    assert len(events) == 1
    data = events[0].data
    assert data["child_key"] == CHILD_KEY
    assert data["event"]["id"] == "NEW"
    assert data["event"]["title"] == "Fotografování tříd"
    assert data["event"]["start"] == "2026-03-20T08:00:00+01:00"

    state = hass.states.get(_entity_id(hass))
    assert state is not None
    assert state.state == "3"
    assert [e["id"] for e in state.attributes["events"]] == ["TODAY", "TWICE", "NEW"]

    await hass.services.async_call(DOMAIN, "refresh_events", {}, blocking=True)
    await hass.async_block_till_done()
    assert len(events) == 1
