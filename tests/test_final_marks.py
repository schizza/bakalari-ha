"""Tests for the final marks coordinator and sensor (term selection, attributes)."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from homeassistant.const import STATE_UNKNOWN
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
from custom_components.bakalari.coordinator_final_marks import (
    BakalariFinalMarksCoordinator,
)
from custom_components.bakalari.sensor_final_marks import (
    compact_term,
    history_entry,
    school_years,
    term_entry,
    term_marks,
)
from tests import fakes

from .test_coordinator import FakeConfigEntry, FakeHass, _make_child_options

# -------- Unit level: coordinator --------


def _term(
    school_year: str,
    semester: str,
    *,
    closed: bool = True,
    average: float | None = 1.5,
    marks: list[tuple[str, str]] | None = None,
    subjects: list[tuple[str, str, str]] | None = None,
) -> dict[str, Any]:
    """Library-shaped term dict (``CertificateTerm.as_dict()``)."""
    return {
        "school_year": school_year,
        "semester": semester,
        "semester_name": f"{semester}.",
        "grade": 6,
        "grade_name": "šestý",
        "year_in_school": 6,
        "repeated": False,
        "closed": closed,
        "achievement_text": "prospěl" if closed else "",
        "marks_average": average,
        "absent_hours": 10 if closed else None,
        "not_excused_hours": 0 if closed else None,
        "certificate_date": "2019-01-31T00:00:00+01:00" if closed else None,
        "final_marks": [
            {
                "id": f"m{i}",
                "subject_id": subject_id,
                "mark_text": mark,
                "mark_date": None,
                "edit_date": None,
            }
            for i, (subject_id, mark) in enumerate(marks or [])
        ],
        "subjects": [
            {"id": sid, "abbrev": abbrev, "name": name}
            for sid, abbrev, name in (subjects or [])
        ],
        "label": f"{school_year}, {semester}. pololetí",
    }


class FakeFinalMarksClient:
    """Fake BakalariClient returning a scripted sequence of snapshots."""

    def __init__(self, snapshots: list[Any]) -> None:
        """Store the snapshots to return, one per call; the last one repeats."""
        self.snapshots = list(snapshots)

    async def async_get_final_marks(self) -> Any:
        """Return the next snapshot."""
        if len(self.snapshots) > 1:
            return self.snapshots.pop(0)
        return self.snapshots[0]


def _make_coordinator(
    monkeypatch: pytest.MonkeyPatch, snapshots: list[Any]
) -> tuple[BakalariFinalMarksCoordinator, str]:
    loop = asyncio.get_event_loop()
    hass = FakeHass(loop)
    ha_frame._hass.hass = hass  # pyright: ignore[]
    monkeypatch.setattr(ha_frame, "report_usage", lambda *a, **k: None)
    entry = FakeConfigEntry(
        entry_id="entry-final",
        options={CONF_CHILDREN: {"c1": _make_child_options("srv", "u1")}},
    )
    children = ChildrenIndex.from_entry(entry)
    child_key = children.children[0].key
    clients = {child_key: FakeFinalMarksClient(snapshots)}
    coord = BakalariFinalMarksCoordinator(hass, entry, children, clients)  # pyright: ignore[]
    return coord, child_key


@pytest.mark.asyncio
async def test_latest_closed_and_current_open(monkeypatch: pytest.MonkeyPatch):
    """The newest closed term and the open current half year are told apart."""
    older = _term("2017/18", "1")
    newer = _term("2017/18", "2", average=1.8)
    current = _term("2018/19", "1", closed=False, average=None)
    coord, ck = _make_coordinator(monkeypatch, [[older, newer, current]])

    coord.data = await coord._async_update_data()

    assert coord.data["last_sync_ok"] is True
    assert coord.select_final_marks(ck) == [older, newer, current]
    assert coord.select_terms(None) == [older, newer, current]
    assert coord.latest_closed(ck) is newer
    assert coord.current_open(ck) is current


@pytest.mark.asyncio
async def test_all_terms_closed_has_no_current(monkeypatch: pytest.MonkeyPatch):
    """Without an open term ``current_open`` is None and the latest is the last."""
    terms = [_term("2017/18", "1"), _term("2017/18", "2")]
    coord, ck = _make_coordinator(monkeypatch, [terms])

    coord.data = await coord._async_update_data()

    assert coord.latest_closed(ck) is terms[1]
    assert coord.current_open(ck) is None


@pytest.mark.asyncio
async def test_empty_and_unknown_child(monkeypatch: pytest.MonkeyPatch):
    """An empty list and an unknown child yield no terms."""
    coord, ck = _make_coordinator(monkeypatch, [[]])

    coord.data = await coord._async_update_data()

    assert coord.has_snapshot(ck)
    assert coord.select_terms(ck) == []
    assert coord.latest_closed(ck) is None
    assert coord.current_open(ck) is None
    assert coord.select_final_marks("unknown") == []
    assert coord.select_terms("unknown") == []
    assert coord.latest_closed("unknown") is None


@pytest.mark.asyncio
async def test_malformed_items_are_skipped(monkeypatch: pytest.MonkeyPatch):
    """Non-dict items are ignored, a term without ``closed`` counts as open."""
    closed = _term("2017/18", "1")
    coord, ck = _make_coordinator(monkeypatch, [["garbage", closed, 42, {}]])

    coord.data = await coord._async_update_data()

    assert coord.select_terms(ck) == [closed, {}]
    assert coord.latest_closed(ck) is closed
    assert coord.current_open(ck) == {}

    # A snapshot that is not a list at all yields nothing.
    coord.data = {"final_marks_by_child": {ck: {"oops": 1}}, "last_sync_ok": True}
    assert coord.select_terms(ck) == []


@pytest.mark.asyncio
async def test_failed_fetch_keeps_previous_snapshot(monkeypatch: pytest.MonkeyPatch):
    """A failed fetch (None) keeps the last good snapshot and flags the sync."""
    good = [_term("2017/18", "1")]
    coord, ck = _make_coordinator(monkeypatch, [good, None])

    coord.data = await coord._async_update_data()
    coord.data = await coord._async_update_data()

    assert coord.data["final_marks_by_child"][ck] is good
    assert coord.data["last_sync_ok"] is False


# -------- Unit level: attribute shaping --------


def test_term_marks_joins_subjects_on_stripped_id() -> None:
    """Marks are joined with the subjects, leading spaces in ids ignored."""
    term = _term(
        "2018/19",
        "1",
        marks=[(" 1", "1"), ("2", "2"), ("99", "3")],
        subjects=[("1", "ČJ", "Český jazyk"), (" 2", "M", "Matematika")],
    )
    assert term_marks(term) == [
        {"subject_id": "1", "abbrev": "ČJ", "name": "Český jazyk", "mark": "1"},
        {"subject_id": "2", "abbrev": "M", "name": "Matematika", "mark": "2"},
        {"subject_id": "99", "abbrev": "", "name": "", "mark": "3"},
    ]
    term["final_marks"].append("garbage")
    term["subjects"].append(None)
    assert len(term_marks(term)) == 3


def test_term_entry_keys_fall_back_to_name_and_id() -> None:
    """The ``{abbrev: mark}`` map uses the name, then the id, when no abbrev."""
    term = _term(
        "2018/19",
        "1",
        average="1.456",  # type: ignore[arg-type]
        marks=[("1", "1"), ("2", "2"), ("3", "N")],
        subjects=[("1", "ČJ", "Český jazyk"), ("2", "", "Matematika")],
    )
    assert term_entry(term) == {
        "label": "2018/19, 1. pololetí",
        "school_year": "2018/19",
        "semester": "1",
        "closed": True,
        "marks_average": 1.46,
        "marks": {"ČJ": "1", "Matematika": "2", "3": "N"},
    }


def test_compact_term_and_history_entry_shapes() -> None:
    """The full and the trend shapes have fixed keys and tolerant values."""
    term = _term("2018/19", "1", closed=False, average="x")  # type: ignore[arg-type]
    term["grade"] = None
    assert compact_term(term) == {
        "school_year": "2018/19",
        "semester": "1",
        "semester_name": "1.",
        "label": "2018/19, 1. pololetí",
        "grade": None,
        "grade_name": "šestý",
        "year_in_school": 6,
        "closed": False,
        "repeated": False,
        "achievement_text": "",
        "marks_average": None,
        "absent_hours": None,
        "not_excused_hours": None,
        "certificate_date": None,
        "marks": [],
    }
    assert history_entry(_term("2018/19", "2", average=1.234)) == {
        "school_year": "2018/19",
        "semester": "2",
        "label": "2018/19, 2. pololetí",
        "closed": True,
        "marks_average": 1.23,
        "absent_hours": 10,
        "not_excused_hours": 0,
        "achievement_text": "prospěl",
    }
    assert compact_term({})["marks"] == []


def test_school_years_distinct_in_order() -> None:
    """School years are listed once each, oldest first, empty ones skipped."""
    terms = [
        _term("2017/18", "1"),
        _term("2017/18", "2"),
        {"school_year": ""},
        _term("2018/19", "1"),
    ]
    assert school_years(terms) == ["2017/18", "2018/19"]


# -------- End to end through a config entry --------

CHILD = {
    "user_id": "child",
    "username": "user",
    "server": "https://example.com",
    "name": "Matyas",
    "surname": "Svoboda",
    "school": "School",
}

SUBJECTS = [
    {"Id": "26", "Abbrev": "Chv", "Name": "Chování"},
    {"Id": "28", "Abbrev": "ČJL", "Name": "Český jazyk a literatura"},
    {"Id": " 10", "Abbrev": "M", "Name": "Matematika"},
]


def _raw_term(
    school_year: str,
    semester: str,
    grade: int,
    *,
    closed: bool = True,
    average: float | None = 1.23,
    marks: tuple[str, str, str] = ("1", "2", "1"),
    absent: int = 23,
) -> dict[str, Any]:
    """Payload shaped like the upstream ``marks/final`` documentation."""
    if not closed:
        return {
            "FinalMarks": [],
            "Subjects": SUBJECTS,
            "GradeName": "druhý",
            "Grade": grade,
            "YearInSchool": grade,
            "SchoolYear": school_year,
            "Semester": semester,
            "SemesterName": f"{semester}.",
            "Repeated": False,
            "Closed": False,
            "AchievementText": "",
            "MarksAverage": None,
            "AbsentHours": None,
            "NotExcusedHours": None,
            "CertificateDate": None,
        }
    return {
        "FinalMarks": [
            {
                "MarkDate": "2018-01-24T20:56:00+01:00",
                "EditDate": "2018-01-24T20:56:00+01:00",
                "MarkText": marks[0],
                "SubjectId": "26",
                "Id": f"{school_year}{semester}a",
            },
            {
                "MarkDate": "2018-01-24T20:56:00+01:00",
                "EditDate": "2018-01-24T20:56:00+01:00",
                "MarkText": marks[1],
                "SubjectId": "28",
                "Id": f"{school_year}{semester}b",
            },
            {
                "MarkDate": "2018-01-27T18:14:00+01:00",
                "EditDate": "2018-01-27T18:14:00+01:00",
                "MarkText": marks[2],
                "SubjectId": "10",
                "Id": f"{school_year}{semester}c",
            },
        ],
        "Subjects": SUBJECTS,
        "GradeName": "první",
        "Grade": grade,
        "YearInSchool": grade,
        "SchoolYear": school_year,
        "Semester": semester,
        "SemesterName": f"{semester}.",
        "Repeated": False,
        "Closed": True,
        "AchievementText": "prospěl s vyznamenáním",
        "MarksAverage": average,
        "AbsentHours": absent,
        "NotExcusedHours": 0,
        "CertificateDate": f"{school_year[:4]}-01-31T00:00:00+01:00",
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
        if s.entity_id.endswith("vysvedceni_matyas")
    ]
    assert len(ids) == 1, [s.entity_id for s in hass.states.async_all()]
    return ids[0]


@pytest.mark.usefixtures("enable_custom_integrations", "fake_api")
async def test_final_marks_sensor_state_and_attributes(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """The state is the latest closed average, the open half year is ``current``."""
    fakes.PAYLOADS["final_marks"] = {
        "CertificateTerms": [
            _raw_term("2017/18", "1", 1),
            _raw_term(
                "2017/18", "2", 1, average=1.456, marks=("1", "3", "2"), absent=11
            ),
            _raw_term("2018/19", "1", 2, closed=False),
        ]
    }

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get(_entity_id(hass))
    assert state is not None
    assert state.state == "1.46"
    assert state.attributes["friendly_name"].endswith("Vysvědčení - Matyas")
    assert state.attributes["state_class"] == "measurement"

    attrs = state.attributes
    assert attrs["child_key"] == "https://example.com|child"
    assert attrs["terms_count"] == 3
    assert attrs["school_years"] == ["2017/18", "2018/19"]
    assert attrs["last_sync_ok"] is True

    latest = attrs["latest"]
    assert latest["label"] == "2017/18, 2. pololetí"
    assert latest["school_year"] == "2017/18"
    assert latest["semester"] == "2"
    assert latest["semester_name"] == "2."
    assert latest["grade"] == 1
    assert latest["grade_name"] == "první"
    assert latest["year_in_school"] == 1
    assert latest["closed"] is True
    assert latest["repeated"] is False
    assert latest["achievement_text"] == "prospěl s vyznamenáním"
    assert latest["marks_average"] == 1.46
    assert latest["absent_hours"] == 11
    assert latest["not_excused_hours"] == 0
    assert latest["certificate_date"] == "2017-01-31T00:00:00+01:00"
    assert latest["marks"] == [
        {"subject_id": "26", "abbrev": "Chv", "name": "Chování", "mark": "1"},
        {
            "subject_id": "28",
            "abbrev": "ČJL",
            "name": "Český jazyk a literatura",
            "mark": "3",
        },
        {"subject_id": "10", "abbrev": "M", "name": "Matematika", "mark": "2"},
    ]

    current = attrs["current"]
    assert current["label"] == "2018/19, 1. pololetí"
    assert current["closed"] is False
    assert current["marks_average"] is None
    assert current["marks"] == []

    assert [h["label"] for h in attrs["history"]] == [
        "2017/18, 1. pololetí",
        "2017/18, 2. pololetí",
        "2018/19, 1. pololetí",
    ]
    assert [h["marks_average"] for h in attrs["history"]] == [1.23, 1.46, None]
    assert "marks" not in attrs["history"][0]

    assert attrs["terms"][0] == {
        "label": "2017/18, 1. pololetí",
        "school_year": "2017/18",
        "semester": "1",
        "closed": True,
        "marks_average": 1.23,
        "marks": {"Chv": "1", "ČJL": "2", "M": "1"},
    }
    assert attrs["terms"][2]["marks"] == {}
    assert hass.services.has_service(DOMAIN, "refresh_final_marks")


@pytest.mark.usefixtures("enable_custom_integrations", "fake_api")
async def test_final_marks_sensor_without_terms(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """A student without certificates has an unknown state and empty attributes."""
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get(_entity_id(hass))
    assert state is not None
    assert state.state == STATE_UNKNOWN
    attrs = state.attributes
    assert attrs["terms_count"] == 0
    assert attrs["school_years"] == []
    assert attrs["latest"] is None
    assert attrs["current"] is None
    assert attrs["history"] == []
    assert attrs["terms"] == []


@pytest.mark.usefixtures("enable_custom_integrations", "fake_api")
async def test_final_marks_attributes_stay_under_recorder_limit(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """Six school years with sixteen subjects each stay well under 16 KB."""
    subjects = [
        {"Id": str(i), "Abbrev": f"P{i}", "Name": f"Předmět číslo {i}"}
        for i in range(16)
    ]
    terms = [
        {
            **_raw_term(f"{year}/{(year + 1) % 100:02d}", semester, year - 2017),
            "FinalMarks": [
                {
                    "MarkDate": None,
                    "EditDate": None,
                    "MarkText": "1",
                    "SubjectId": s["Id"],
                    "Id": f"{year}{semester}{s['Id']}",
                }
                for s in subjects
            ],
            "Subjects": subjects,
        }
        for year in range(2018, 2024)
        for semester in ("1", "2")
    ]
    fakes.PAYLOADS["final_marks"] = {"CertificateTerms": terms}

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get(_entity_id(hass))
    assert state is not None
    assert state.attributes["terms_count"] == 12
    assert len(state.attributes["latest"]["marks"]) == 16
    recorded = {
        k: v for k, v in state.attributes.items() if k not in ("terms", "history")
    }
    assert len(json.dumps(recorded, ensure_ascii=False)) < 4096
    assert len(json.dumps(dict(state.attributes), ensure_ascii=False)) < 16384
