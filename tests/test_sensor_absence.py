"""End-to-end test of the absence sensor through a real config entry setup."""

from __future__ import annotations

from datetime import timedelta
from typing import Any
from unittest.mock import patch

from async_bakalari_api.absence import Absence as RealAbsence
from async_bakalari_api.timetable import TimetableWeek
from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT, PERCENTAGE, STATE_UNKNOWN
from homeassistant.core import Event, HomeAssistant
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.bakalari.const import (
    CONF_ACCESS_TOKEN,
    CONF_CHILDREN,
    CONF_CREDENTIALS,
    CONF_REFRESH_TOKEN,
    DOMAIN,
)
from custom_components.bakalari.coordinator_absence import EVENT_NEW_ABSENCE

CHILD = {
    "user_id": "child",
    "username": "user",
    "server": "https://example.com",
    "name": "Matyas",
    "surname": "Svoboda",
    "school": "School",
}


def _payload(extra_days: list[dict[str, Any]] | None = None, subjects: bool = True):
    """Payload shaped like the real endpoint response."""
    days = [
        {
            "Date": "2024-03-04T00:00:00+01:00",
            "Unsolved": 0,
            "Ok": 5,
            "Missed": 1,
            "Late": 0,
            "Soon": 0,
            "School": 2,
            "DistanceTeaching": 0,
        },
        {
            "Date": "2024-03-05T00:00:00+01:00",
            "Unsolved": 1,
            "Ok": 0,
            "Missed": 0,
            "Late": 1,
            "Soon": 0,
            "School": 0,
            "DistanceTeaching": 0,
        },
        {
            "Date": "2024-03-06T00:00:00+01:00",
            "Unsolved": 0,
            "Ok": 0,
            "Missed": 0,
            "Late": 0,
            "Soon": 0,
            "School": 0,
            "DistanceTeaching": 0,
        },
        *(extra_days or []),
    ]
    return {
        "PercentageThreshold": 0.18,
        "Absences": days,
        "AbsencesPerSubject": [
            {"SubjectName": "Český jazyk", "LessonsCount": 18, "Base": 3},
            {"SubjectName": "Matematika", "LessonsCount": 22, "Base": 5},
        ]
        if subjects
        else [],
    }


PAYLOAD: dict[str, Any] = {}


class FakeLib:
    """Stand-in for async_bakalari_api.Bakalari."""

    def __init__(self, *, server=None, credentials=None, session=None, **_: Any):
        """Store what the client passes in."""
        self.server = server
        self.credentials = credentials
        self.session = session


class FakeMessages:
    """Empty Komens message container."""

    def count_messages(self) -> int:
        """No messages."""
        return 0

    def get_messages_by_date(self, *_: Any) -> list[Any]:
        """No messages."""
        return []


class FakeKomens:
    """Komens without messages."""

    def __init__(self, lib: FakeLib) -> None:
        """Keep the lib."""
        self.lib = lib
        self.messages = FakeMessages()

    async def fetch_messages(self) -> None:
        """Nothing to fetch."""

    async def fetch_noticeboard(self) -> FakeMessages:
        """Nothing on the noticeboard."""
        return FakeMessages()


class FakeTimetable:
    """Empty timetable."""

    def __init__(self, lib: FakeLib) -> None:
        """Keep the lib."""
        self.lib = lib

    async def fetch_permanent(self) -> TimetableWeek:
        """Empty week."""
        return TimetableWeek()

    async def fetch_actual(self, _d: Any) -> TimetableWeek:
        """Empty week."""
        return TimetableWeek()


class FakeMarks:
    """No marks."""

    def __init__(self, lib: FakeLib) -> None:
        """Keep the lib."""
        self.lib = lib

    async def fetch_marks(self) -> None:
        """Nothing to fetch."""

    async def get_snapshot(self, **_: Any) -> dict[str, Any]:
        """Empty snapshot."""
        return {"subjects": {}, "marks_grouped": {}, "marks_flat": []}

    async def get_all_marks_summary(self) -> dict[str, str]:
        """Empty summary."""
        return {}


class FakeAbsence:
    """Absence client that parses the module-level PAYLOAD with the real parser."""

    def __init__(self, lib: FakeLib) -> None:
        """Keep the lib."""
        self.lib = lib

    async def fetch(self):
        """Parse the current payload."""
        return RealAbsence.parse(PAYLOAD)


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
def fake_api():
    """Replace the library classes the client instantiates."""
    with (
        patch("custom_components.bakalari.api.Bakalari", FakeLib),
        patch("custom_components.bakalari.api.Komens", FakeKomens),
        patch("custom_components.bakalari.api.Timetable", FakeTimetable),
        patch("custom_components.bakalari.api.Marks", FakeMarks),
        patch("custom_components.bakalari.api.Absence", FakeAbsence),
    ):
        yield


def _absence_entity_id(hass: HomeAssistant) -> str:
    ids = [
        s.entity_id for s in hass.states.async_all("sensor") if "absence" in s.entity_id
    ]
    assert len(ids) == 1, [s.entity_id for s in hass.states.async_all()]
    return ids[0]


async def test_absence_sensor_state_and_attributes(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    entry: MockConfigEntry,
    fake_api: None,
) -> None:
    """The sensor shows the percentage and exposes the breakdown."""
    PAYLOAD.clear()
    PAYLOAD.update(_payload())

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get(_absence_entity_id(hass))
    assert state is not None
    assert state.state == "20.0"  # 8 missed of 40 taught lessons
    assert state.attributes[ATTR_UNIT_OF_MEASUREMENT] == PERCENTAGE
    assert state.attributes["friendly_name"].endswith("Absence - Matyas")

    attrs = state.attributes
    assert attrs["excused"] == 5
    assert attrs["unexcused"] == 1
    assert attrs["unsolved"] == 1
    assert attrs["late"] == 1
    assert attrs["soon"] == 0
    assert attrs["school"] == 2
    assert attrs["distance_teaching"] == 0
    assert attrs["absent_total"] == 7
    assert attrs["lessons_total"] == 40
    assert attrs["absences_total"] == 8
    assert attrs["percentage_threshold"] == 18.0
    assert attrs["over_threshold"] is True
    assert attrs["has_subjects"] is True
    assert attrs["last_sync_ok"] is True
    assert [s["name"] for s in attrs["per_subject"]] == ["Český jazyk", "Matematika"]
    assert attrs["per_subject"][1]["percentage"] == pytest.approx(22.73)
    # The empty 2024-03-06 is left out of per_day
    assert [d["date"] for d in attrs["per_day"]] == ["2024-03-04", "2024-03-05"]
    assert attrs["days_with_absence"] == 2
    assert attrs["per_day"][0]["absent"] == 6

    assert hass.services.has_service(DOMAIN, "refresh_absence")


async def test_absence_sensor_unknown_without_subject_permission(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    entry: MockConfigEntry,
    fake_api: None,
) -> None:
    """Without AbsencesPerSubject the state is unknown but counters remain."""
    PAYLOAD.clear()
    PAYLOAD.update(_payload(subjects=False))

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get(_absence_entity_id(hass))
    assert state is not None
    assert state.state == STATE_UNKNOWN
    assert state.attributes["excused"] == 5
    assert state.attributes["lessons_total"] is None
    assert state.attributes["percentage_threshold"] == 18.0
    assert state.attributes["over_threshold"] is None
    assert state.attributes["has_subjects"] is False
    assert state.attributes["per_subject"] == []


async def test_new_absence_event_and_service_refresh(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    entry: MockConfigEntry,
    fake_api: None,
) -> None:
    """A new absent day fires bakalari_new_absence on refresh, not on the first fetch."""
    PAYLOAD.clear()
    PAYLOAD.update(_payload())

    events: list[Event] = []
    hass.bus.async_listen(EVENT_NEW_ABSENCE, events.append)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert events == []

    # The school records two more missed lessons on a new day.
    PAYLOAD.clear()
    PAYLOAD.update(
        _payload(
            extra_days=[
                {
                    "Date": "2024-03-07T00:00:00+01:00",
                    "Unsolved": 2,
                    "Ok": 0,
                    "Missed": 0,
                    "Late": 0,
                    "Soon": 0,
                    "School": 0,
                    "DistanceTeaching": 0,
                }
            ]
        )
    )
    await hass.services.async_call(DOMAIN, "refresh_absence", {}, blocking=True)
    await hass.async_block_till_done()

    assert len(events) == 1
    data = events[0].data
    assert data["child_key"] == "https://example.com|child"
    assert data["day"]["date"] == "2024-03-07"
    assert data["day"]["unsolved"] == 2
    assert data["previous"] is None

    state = hass.states.get(_absence_entity_id(hass))
    assert state is not None
    assert state.attributes["unsolved"] == 3
    assert state.attributes["days_with_absence"] == 3

    # The scheduled poll (about an hour) picks the same data up without new events.
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=70))
    await hass.async_block_till_done()
    assert len(events) == 1
