"""Tests for the subjects coordinator and sensor (sorting, teacher dedup)."""

from __future__ import annotations

import asyncio
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import frame as ha_frame
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.bakalari.children import ChildrenIndex
from custom_components.bakalari.const import (
    CONF_ACCESS_TOKEN,
    CONF_CHILDREN,
    CONF_CREDENTIALS,
    CONF_REFRESH_TOKEN,
    DOMAIN,
)
from custom_components.bakalari.coordinator_subjects import (
    BakalariSubjectsCoordinator,
)
from custom_components.bakalari.sensor_subjects import (
    BakalariSubjectsSensor,
    collation_key,
    compact_subjects,
    compact_teacher,
    compact_teachers,
    teacher_phones,
)
from tests import fakes

from .test_coordinator import FakeConfigEntry, FakeHass, _make_child_options

# -------- Unit level: coordinator --------


def _teacher(tid: str, name: str, **extra: Any) -> dict[str, Any]:
    """Library-shaped teacher dict (``asdict(Teacher)``)."""
    return {
        "id": tid,
        "name": name,
        "abbrev": extra.get("abbrev", name[:2]),
        "email": extra.get("email", ""),
        "web": extra.get("web", ""),
        "school_phone": extra.get("school_phone", ""),
        "home_phone": extra.get("home_phone", ""),
        "mobile_phone": extra.get("mobile_phone", ""),
    }


def _subject(
    sid: str, name: str, abbrev: str, teacher: dict[str, Any] | None
) -> dict[str, Any]:
    """Library-shaped subject dict (``Subject.as_dict()``)."""
    return {"id": sid, "name": name, "abbrev": abbrev, "teacher": teacher}


class FakeSubjectsClient:
    """Fake BakalariClient returning a scripted sequence of snapshots."""

    def __init__(self, snapshots: list[Any]) -> None:
        """Store the snapshots to return, one per call; the last one repeats."""
        self.snapshots = list(snapshots)

    async def async_get_subjects(self) -> Any:
        """Return the next snapshot."""
        if len(self.snapshots) > 1:
            return self.snapshots.pop(0)
        return self.snapshots[0]


def _make_coordinator(
    monkeypatch: pytest.MonkeyPatch, snapshots: list[Any]
) -> tuple[BakalariSubjectsCoordinator, str]:
    loop = asyncio.get_event_loop()
    hass = FakeHass(loop)
    ha_frame._hass.hass = hass  # pyright: ignore[]
    monkeypatch.setattr(ha_frame, "report_usage", lambda *a, **k: None)
    entry = FakeConfigEntry(
        entry_id="entry-subjects",
        options={CONF_CHILDREN: {"c1": _make_child_options("srv", "u1")}},
    )
    children = ChildrenIndex.from_entry(entry)
    child_key = children.children[0].key
    clients = {child_key: FakeSubjectsClient(snapshots)}
    coord = BakalariSubjectsCoordinator(hass, entry, children, clients)  # pyright: ignore[]
    return coord, child_key


@pytest.mark.asyncio
async def test_snapshot_select_and_fallback(monkeypatch: pytest.MonkeyPatch):
    """The snapshot is cached per child and kept over a failed fetch."""
    good = [_subject("1", "Matematika", "M", _teacher("T1", "Nováková"))]
    coord, ck = _make_coordinator(monkeypatch, [good, None])

    coord.data = await coord._async_update_data()
    assert coord.data["last_sync_ok"] is True
    assert coord.select_subjects(ck) is good
    assert coord.select_subjects(None) is good
    assert coord.select_subjects("unknown") == []

    coord.data = await coord._async_update_data()
    assert coord.data["subjects_by_child"][ck] is good
    assert coord.data["last_sync_ok"] is False


@pytest.mark.asyncio
async def test_sensor_unknown_before_first_fetch(monkeypatch: pytest.MonkeyPatch):
    """Without a snapshot the sensor state is None and the lists are empty."""
    coord, _ck = _make_coordinator(monkeypatch, [[]])
    sensor = BakalariSubjectsSensor(coord, coord.children_index.children[0])

    assert sensor.native_value is None
    assert sensor.extra_state_attributes["subjects"] == []
    assert sensor.extra_state_attributes["teachers"] == []
    assert sensor.extra_state_attributes["last_sync_ok"] is False

    coord.data = await coord._async_update_data()
    assert sensor.native_value == 0


# -------- Unit level: attribute shaping --------


def test_collation_key_ignores_diacritics_first() -> None:
    """Accented letters sort with their base letter, the accent breaks ties."""
    names = ["Zeměpis", "Český jazyk", "chemie", "Cvičení", "Anglický jazyk", "Čeština"]
    assert sorted(names, key=collation_key) == [
        "Anglický jazyk",
        "Český jazyk",
        "Čeština",
        "chemie",
        "Cvičení",
        "Zeměpis",
    ]
    assert collation_key("Č") == ("c", "č")


def test_teacher_phones_order_and_blanks() -> None:
    """Phones come in the order school, mobile, home, blanks dropped."""
    teacher = _teacher(
        "T1", "X", school_phone=" 111 ", mobile_phone="", home_phone="333"
    )
    assert teacher_phones(teacher) == ["111", "333"]
    assert teacher_phones({"school_phone": None}) == []


def test_compact_teacher_shape() -> None:
    """A teacher has fixed keys, a missing or id-less teacher is None."""
    assert compact_teacher(None) is None
    assert compact_teacher({"name": "bez id"}) is None
    assert compact_teacher(
        _teacher("T1", "Nováková Jana", email="n@skola.cz", mobile_phone="777")
    ) == {
        "id": "T1",
        "name": "Nováková Jana",
        "abbrev": "No",
        "email": "n@skola.cz",
        "web": "",
        "phones": ["777"],
    }


def test_compact_subjects_sorts_and_strips() -> None:
    """Subjects are sorted by name case-insensitively, ids stripped, junk skipped."""
    snapshot = [
        _subject(" 3", "Zeměpis", "Z", None),
        _subject("1", "český jazyk", "ČJ", _teacher("T1", "Nováková")),
        _subject("2", "Anglický jazyk", "AJ", _teacher("T2", "Brown")),
        _subject("4", "Anglický jazyk", "AJK", _teacher("T2", "Brown")),
        {"name": "bez id"},
        "garbage",
    ]
    subjects = compact_subjects(snapshot)
    assert [(s["id"], s["abbrev"]) for s in subjects] == [
        ("2", "AJ"),
        ("4", "AJK"),
        ("1", "ČJ"),
        ("3", "Z"),
    ]
    assert subjects[3]["teacher"] is None
    assert subjects[2]["teacher"]["name"] == "Nováková"
    assert compact_subjects([]) == []


def test_compact_teachers_dedups_by_id() -> None:
    """One row per teacher, sorted by name, listing the subjects they teach."""
    subjects = compact_subjects(
        [
            _subject(
                "1", "Matematika", "M", _teacher("T1", "Nováková", email="n@s.cz")
            ),
            _subject("2", "Fyzika", "F", _teacher("T1", "Nováková", email="n@s.cz")),
            _subject("3", "Dějepis", "", _teacher("T2", "Adam", mobile_phone="777")),
            _subject("4", "Tělocvik", "TV", None),
        ]
    )
    teachers = compact_teachers(subjects)
    assert teachers == [
        {
            "id": "T2",
            "name": "Adam",
            "abbrev": "Ad",
            "email": "",
            "web": "",
            "phones": ["777"],
            "subjects": ["Dějepis"],
        },
        {
            "id": "T1",
            "name": "Nováková",
            "abbrev": "No",
            "email": "n@s.cz",
            "web": "",
            "phones": [],
            "subjects": ["F", "M"],
        },
    ]
    assert compact_teachers([]) == []


# -------- End to end through a config entry --------

CHILD = {
    "user_id": "child",
    "username": "user",
    "server": "https://example.com",
    "name": "Matyas",
    "surname": "Svoboda",
    "school": "School",
}

PAYLOAD = {
    "Subjects": [
        {
            "SubjectID": "28",
            "SubjectName": "Český jazyk a literatura",
            "SubjectAbbrev": "ČJL",
            "TeacherID": "UZBNM",
            "TeacherName": "Příjmení Jméno",
            "TeacherAbbrev": "Př",
            "TeacherEmail": "email@skola.cz",
            "TeacherWeb": "",
            "TeacherSchoolPhone": None,
            "TeacherHomePhone": None,
            "TeacherMobilePhone": None,
        },
        {
            "SubjectID": " 10",
            "SubjectName": "Matematika",
            "SubjectAbbrev": "M",
            "TeacherID": "UQ3EV",
            "TeacherName": "Nováková Jana",
            "TeacherAbbrev": "No",
            "TeacherEmail": "novakova@skola.cz",
            "TeacherWeb": "https://skola.cz/novakova",
            "TeacherSchoolPhone": "123 456 789",
            "TeacherHomePhone": None,
            "TeacherMobilePhone": "777 888 999",
        },
        {
            "SubjectID": "11",
            "SubjectName": "Fyzika",
            "SubjectAbbrev": "F",
            "TeacherID": "UQ3EV",
            "TeacherName": "Nováková Jana",
            "TeacherAbbrev": "No",
            "TeacherEmail": "novakova@skola.cz",
            "TeacherWeb": "https://skola.cz/novakova",
            "TeacherSchoolPhone": "123 456 789",
            "TeacherHomePhone": None,
            "TeacherMobilePhone": "777 888 999",
        },
        {
            "SubjectID": "40",
            "SubjectName": "Třídnická hodina",
            "SubjectAbbrev": "TH",
            "TeacherID": None,
            "TeacherName": None,
            "TeacherAbbrev": None,
            "TeacherEmail": None,
            "TeacherWeb": None,
            "TeacherSchoolPhone": None,
            "TeacherHomePhone": None,
            "TeacherMobilePhone": None,
        },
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
        options={CONF_CHILDREN: {"child": dict(CHILD)}},
    )
    entry.add_to_hass(hass)
    return entry


def _entity_id(hass: HomeAssistant) -> str:
    ids = [
        s.entity_id
        for s in hass.states.async_all("sensor")
        if s.entity_id.endswith("predmety_matyas")
    ]
    assert len(ids) == 1, [s.entity_id for s in hass.states.async_all()]
    return ids[0]


@pytest.mark.usefixtures("enable_custom_integrations", "fake_api")
async def test_subjects_sensor_state_and_attributes(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """The sensor counts the subjects and lists them with their teachers."""
    fakes.PAYLOADS["subjects"] = PAYLOAD

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get(_entity_id(hass))
    assert state is not None
    assert state.state == "4"
    assert state.attributes["friendly_name"].endswith("Předměty - Matyas")

    attrs = state.attributes
    assert attrs["child_key"] == "https://example.com|child"
    assert attrs["last_sync_ok"] is True
    assert [s["name"] for s in attrs["subjects"]] == [
        "Český jazyk a literatura",
        "Fyzika",
        "Matematika",
        "Třídnická hodina",
    ]
    assert attrs["subjects"][0] == {
        "id": "28",
        "abbrev": "ČJL",
        "name": "Český jazyk a literatura",
        "teacher": {
            "id": "UZBNM",
            "name": "Příjmení Jméno",
            "abbrev": "Př",
            "email": "email@skola.cz",
            "web": "",
            "phones": [],
        },
    }
    assert attrs["subjects"][2]["id"] == "10"
    assert attrs["subjects"][2]["teacher"]["phones"] == ["123 456 789", "777 888 999"]
    assert attrs["subjects"][3]["teacher"] is None

    assert attrs["teachers"] == [
        {
            "id": "UQ3EV",
            "name": "Nováková Jana",
            "abbrev": "No",
            "email": "novakova@skola.cz",
            "web": "https://skola.cz/novakova",
            "phones": ["123 456 789", "777 888 999"],
            "subjects": ["F", "M"],
        },
        {
            "id": "UZBNM",
            "name": "Příjmení Jméno",
            "abbrev": "Př",
            "email": "email@skola.cz",
            "web": "",
            "phones": [],
            "subjects": ["ČJL"],
        },
    ]
    assert hass.services.has_service(DOMAIN, "refresh_subjects")


@pytest.mark.usefixtures("enable_custom_integrations", "fake_api")
async def test_subjects_sensor_without_subjects(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """A student without subjects has a zero sensor with empty lists."""
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get(_entity_id(hass))
    assert state is not None
    assert state.state == "0"
    assert state.attributes["subjects"] == []
    assert state.attributes["teachers"] == []
