"""Tests for the measures coordinator and sensor (diff, events, attributes)."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from typing import Any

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
from custom_components.bakalari.coordinator_measures import (
    CONF_SCAN_INTERVAL_MEASURES,
    EVENT_NEW_MEASURE,
    BakalariMeasuresCoordinator,
    measure_key,
)
from custom_components.bakalari.sensor_measures import (
    MEASURE_TEXT_LIMIT,
    MEASURES_LIMIT,
    BakalariMeasuresSensor,
    compact_measure,
    summarize_measures,
)
from tests import fakes

from .test_coordinator import FakeConfigEntry, FakeHass, _make_child_options

# -------- Unit level: coordinator --------


def _measure(
    date: str,
    type_id: str = "pTU",
    text: str = "text",
    school_year: str = "2018/19",
    semester: str = "1",
) -> dict[str, Any]:
    """Library-shaped measure dict (``Measure.as_dict()``)."""
    return {
        "school_year": school_year,
        "semester": semester,
        "type_label": "pochvala" if type_id.startswith("p") else "důtka",
        "date": date,
        "type_id": type_id,
        "text": text,
        "is_praise": type_id.startswith("p"),
    }


class FakeMeasuresClient:
    """Fake BakalariClient returning a scripted sequence of snapshots."""

    def __init__(self, snapshots: list[Any]) -> None:
        """Store the snapshots to return, one per call; the last one repeats."""
        self.snapshots = list(snapshots)

    async def async_get_measures(self) -> Any:
        """Return the next snapshot."""
        if len(self.snapshots) > 1:
            return self.snapshots.pop(0)
        return self.snapshots[0]


def _make_coordinator(
    monkeypatch: pytest.MonkeyPatch, snapshots: list[Any]
) -> tuple[BakalariMeasuresCoordinator, FakeHass, str]:
    loop = asyncio.get_event_loop()
    hass = FakeHass(loop)
    ha_frame._hass.hass = hass  # pyright: ignore[]
    monkeypatch.setattr(ha_frame, "report_usage", lambda *a, **k: None)
    entry = FakeConfigEntry(
        entry_id="entry-measures",
        options={CONF_CHILDREN: {"c1": _make_child_options("srv", "u1")}},
    )
    children = ChildrenIndex.from_entry(entry)
    child_key = children.children[0].key
    clients = {child_key: FakeMeasuresClient(snapshots)}
    coord = BakalariMeasuresCoordinator(hass, entry, children, clients)  # pyright: ignore[]
    return coord, hass, child_key


def test_measure_key_identifies_a_measure() -> None:
    """The key is built from year, semester, type, date and text only."""
    a = _measure("2019-02-18", "dTU", "za chování")
    b = {**a, "type_label": "jiný popisek", "is_praise": True}
    assert measure_key(a) == ("2018/19", "1", "dTU", "2019-02-18", "za chování")
    assert measure_key(a) == measure_key(b)
    assert measure_key({}) == ("", "", "", "", "")
    assert measure_key(a) != measure_key({**a, "text": "jiný text"})


@pytest.mark.asyncio
async def test_first_fetch_seeds_without_events(monkeypatch: pytest.MonkeyPatch):
    """The first fetch stores the snapshot and does not replay history as new."""
    snap = [_measure("2019-02-18", "dTU"), _measure("2018-04-16")]
    coord, hass, ck = _make_coordinator(monkeypatch, [snap])

    data = await coord._async_update_data()

    assert data["measures_by_child"][ck] is snap
    assert data["last_sync_ok"] is True
    assert hass.bus.events == []
    coord.data = data
    assert coord.select_measures(ck) is snap
    assert coord.select_measures(None) is snap
    assert coord.select_measures("unknown") == []
    assert coord.has_snapshot(ck)


@pytest.mark.asyncio
async def test_new_measures_fire_events_oldest_first(monkeypatch: pytest.MonkeyPatch):
    """Measures not seen before fire one event each, in chronological order."""
    old = _measure("2018-04-16")
    first = [old]
    newer = _measure("2019-03-01", "pŘŠ", "za reprezentaci školy")
    newest = _measure("2019-05-20", "dTU", "za pozdní příchody")
    second = [newest, newer, old, "garbage"]
    coord, hass, ck = _make_coordinator(monkeypatch, [first, second])

    coord.data = await coord._async_update_data()
    assert hass.bus.events == []

    coord.data = await coord._async_update_data()

    assert [e[0] for e in hass.bus.events] == [EVENT_NEW_MEASURE, EVENT_NEW_MEASURE]
    assert [e[1]["measure"]["date"] for e in hass.bus.events] == [
        "2019-03-01",
        "2019-05-20",
    ]
    assert hass.bus.events[0][1]["child_key"] == ck
    assert hass.bus.events[0][1]["measure"] == newer

    # Unchanged snapshot: nothing new.
    hass.bus.events.clear()
    coord.data = await coord._async_update_data()
    assert hass.bus.events == []


@pytest.mark.asyncio
async def test_measure_returning_after_a_gap_is_not_announced_again(
    monkeypatch: pytest.MonkeyPatch,
):
    """Seen keys survive a response that momentarily lacks the measure."""
    old = _measure("2018-04-16")
    newer = _measure("2019-03-01", "pŘŠ", "za reprezentaci školy")
    coord, hass, _ck = _make_coordinator(
        monkeypatch, [[old], [newer, old], [], [newer, old]]
    )

    coord.data = await coord._async_update_data()
    coord.data = await coord._async_update_data()
    assert len(hass.bus.events) == 1
    hass.bus.events.clear()

    coord.data = await coord._async_update_data()
    coord.data = await coord._async_update_data()
    assert hass.bus.events == []


@pytest.mark.asyncio
async def test_failed_fetch_keeps_previous_snapshot(monkeypatch: pytest.MonkeyPatch):
    """A failed fetch (None) keeps the last good snapshot and flags the sync."""
    good = [_measure("2018-04-16")]
    coord, hass, ck = _make_coordinator(monkeypatch, [good, None])

    coord.data = await coord._async_update_data()
    coord.data = await coord._async_update_data()

    assert coord.data["measures_by_child"][ck] is good
    assert coord.data["last_sync_ok"] is False
    assert hass.bus.events == []


@pytest.mark.asyncio
async def test_event_failure_is_logged_not_raised(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
):
    """A failing event bus does not break the refresh."""
    coord, hass, ck = _make_coordinator(
        monkeypatch, [[_measure("2018-04-16")], [_measure("2019-01-01")]]
    )

    def boom(*_: Any, **__: Any) -> None:
        raise RuntimeError("bus down")

    coord.data = await coord._async_update_data()
    monkeypatch.setattr(hass.bus, "async_fire", boom)
    coord.data = await coord._async_update_data()

    assert coord.data["measures_by_child"][ck] == [_measure("2019-01-01")]
    assert "Failed to fire new measure event" in caplog.text


@pytest.mark.asyncio
async def test_sensor_unknown_before_first_fetch(monkeypatch: pytest.MonkeyPatch):
    """Without a snapshot the sensor state is None and the counters are zero."""
    coord, _hass, _ck = _make_coordinator(monkeypatch, [[_measure("2018-04-16")]])
    sensor = BakalariMeasuresSensor(coord, coord.children_index.children[0])

    assert sensor.native_value is None
    assert sensor.extra_state_attributes["praises"] == 0
    assert sensor.extra_state_attributes["latest"] is None

    coord.data = await coord._async_update_data()
    assert sensor.native_value == 1
    assert sensor.extra_state_attributes["praises"] == 1


# -------- Unit level: attribute shaping --------


def test_compact_measure_trims_text_and_normalises_fields() -> None:
    """The attribute row has fixed keys, the text is capped."""
    long_text = "x" * (MEASURE_TEXT_LIMIT + 50)
    row = compact_measure(
        {"school_year": "2018/19", "type_id": None, "text": long_text, "date": None}
    )
    assert row == {
        "school_year": "2018/19",
        "semester": "",
        "date": None,
        "type_id": "",
        "type_label": "",
        "text": "x" * MEASURE_TEXT_LIMIT,
        "is_praise": False,
    }


def test_summarize_measures_counts_and_groups() -> None:
    """Counters, latest, per-year buckets (newest year first) and the cap."""
    snapshot = [
        _measure("2020-01-10", "dTU", school_year="2019/20"),
        _measure("2019-05-20", "pTU", school_year="2018/19"),
        _measure("2019-02-18", "dŘŠ", school_year="2018/19"),
        _measure(None, "pTU", school_year="2017/18"),  # type: ignore[arg-type]
        "garbage",
    ]
    summary = summarize_measures(snapshot)

    assert summary["praises"] == 2
    assert summary["reprimands"] == 2
    assert summary["latest"]["date"] == "2020-01-10"
    assert [m["date"] for m in summary["measures"]] == [
        "2020-01-10",
        "2019-05-20",
        "2019-02-18",
        None,
    ]
    assert list(summary["by_school_year"]) == ["2019/20", "2018/19", "2017/18"]
    assert summary["by_school_year"] == {
        "2019/20": {"praises": 0, "reprimands": 1},
        "2018/19": {"praises": 1, "reprimands": 1},
        "2017/18": {"praises": 1, "reprimands": 0},
    }

    assert summarize_measures([]) == {
        "praises": 0,
        "reprimands": 0,
        "latest": None,
        "measures": [],
        "by_school_year": {},
    }

    many = [_measure(f"2019-01-{i % 28 + 1:02d}") for i in range(MEASURES_LIMIT + 20)]
    capped = summarize_measures(many)
    assert len(capped["measures"]) == MEASURES_LIMIT
    assert capped["praises"] == MEASURES_LIMIT + 20


# -------- End to end through a config entry --------

CHILD = {
    "user_id": "child",
    "username": "user",
    "server": "https://example.com",
    "name": "Matyas",
    "surname": "Svoboda",
    "school": "School",
}

REPRIMAND = {
    "SchoolYear": "2018/19",
    "Semester": "2",
    "TypeLabel": "důtka třídního učitele",
    "Date": "2019-02-18T00:00:00+01:00",
    "TypeId": "dTU",
    "Text": "Důtka tř&#237;dn&#237;ho učitele za nevhodn&#233; chov&#225;n&#237; během vyučov&#225;n&#237;",
}
PRAISE = {
    "SchoolYear": "2017/18",
    "Semester": "2",
    "TypeLabel": "pochvala třídního učitele",
    "Date": "2018-04-16T00:00:00+02:00",
    "TypeId": "pTU",
    "Text": "za &#250;čast v olympi&#225;d&#225;ch z odborn&#253;ch předmětů",
}
NEW_PRAISE = {
    "SchoolYear": "2019/20",
    "Semester": "1",
    "TypeLabel": "pochvala ředitele školy",
    "Date": "2019-12-20T00:00:00+01:00",
    "TypeId": "pŘŠ",
    "Text": "za reprezentaci školy",
}


@pytest.fixture
def entry(hass: HomeAssistant) -> MockConfigEntry:
    """One child with tokens and a short measures poll."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        data={
            CONF_CREDENTIALS: {
                "child": {CONF_ACCESS_TOKEN: "a", CONF_REFRESH_TOKEN: "r"}
            }
        },
        options={
            CONF_CHILDREN: {"child": dict(CHILD)},
            CONF_SCAN_INTERVAL_MEASURES: 60,
        },
    )
    entry.add_to_hass(hass)
    return entry


def _entity_id(hass: HomeAssistant) -> str:
    ids = [
        s.entity_id
        for s in hass.states.async_all("sensor")
        if s.entity_id.endswith("vychovna_opatreni_matyas")
    ]
    assert len(ids) == 1, [s.entity_id for s in hass.states.async_all()]
    return ids[0]


@pytest.mark.usefixtures("enable_custom_integrations", "fake_api")
async def test_measures_sensor_state_and_attributes(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """The sensor counts the measures and exposes the compact list."""
    fakes.PAYLOADS["measures"] = {"PedagogicalMeasures": [PRAISE, REPRIMAND]}

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get(_entity_id(hass))
    assert state is not None
    assert state.state == "2"
    assert state.attributes["friendly_name"].endswith("Výchovná opatření - Matyas")

    attrs = state.attributes
    assert attrs["child_key"] == "https://example.com|child"
    assert attrs["praises"] == 1
    assert attrs["reprimands"] == 1
    assert attrs["last_sync_ok"] is True
    assert attrs["latest"] == {
        "school_year": "2018/19",
        "semester": "2",
        "date": "2019-02-18",
        "type_id": "dTU",
        "type_label": "důtka třídního učitele",
        "text": "Důtka třídního učitele za nevhodné chování během vyučování",
        "is_praise": False,
    }
    assert [m["date"] for m in attrs["measures"]] == ["2019-02-18", "2018-04-16"]
    assert attrs["measures"][1]["text"] == "za účast v olympiádách z odborných předmětů"
    assert attrs["by_school_year"] == {
        "2018/19": {"praises": 0, "reprimands": 1},
        "2017/18": {"praises": 1, "reprimands": 0},
    }
    assert hass.services.has_service(DOMAIN, "refresh_measures")


@pytest.mark.usefixtures("enable_custom_integrations", "fake_api")
async def test_new_measure_event_on_scheduled_refresh(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """A measure added between polls fires bakalari_new_measure, not the history."""
    fakes.PAYLOADS["measures"] = {"PedagogicalMeasures": [PRAISE, REPRIMAND]}
    events: list[Event] = []
    hass.bus.async_listen(EVENT_NEW_MEASURE, events.append)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert events == []

    fakes.PAYLOADS["measures"] = {
        "PedagogicalMeasures": [PRAISE, NEW_PRAISE, REPRIMAND]
    }
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=2))
    await hass.async_block_till_done()

    assert len(events) == 1
    data = events[0].data
    assert data["child_key"] == "https://example.com|child"
    assert data["measure"] == {
        "school_year": "2019/20",
        "semester": "1",
        "type_label": "pochvala ředitele školy",
        "date": "2019-12-20",
        "type_id": "pŘŠ",
        "text": "za reprezentaci školy",
        "is_praise": True,
    }

    state = hass.states.get(_entity_id(hass))
    assert state is not None
    assert state.state == "3"
    assert state.attributes["praises"] == 2
    assert state.attributes["latest"]["type_id"] == "pŘŠ"

    # The next poll sees the same data: no new events.
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=4))
    await hass.async_block_till_done()
    assert len(events) == 1


@pytest.mark.usefixtures("enable_custom_integrations", "fake_api")
async def test_measures_sensor_without_measures(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """A student without measures has a zero sensor with empty attributes."""
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get(_entity_id(hass))
    assert state is not None
    assert state.state == "0"
    assert state.attributes["latest"] is None
    assert state.attributes["measures"] == []
    assert state.attributes["by_school_year"] == {}
