"""User profile and presence: coordinators, binary sensor and profile sensor."""

from __future__ import annotations

import asyncio
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import frame as ha_frame
from homeassistant.helpers.update_coordinator import UpdateFailed
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.bakalari.children import ChildrenIndex
from custom_components.bakalari.const import CONF_CHILDREN, DOMAIN
from custom_components.bakalari.coordinator_presence import (
    BakalariPresenceCoordinator,
)
from custom_components.bakalari.coordinator_user import BakalariUserCoordinator
from tests import fakes
from tests.conftest import CHILD_KEY

from .test_coordinator import FakeConfigEntry, FakeHass, _make_child_options

PROFILE: dict[str, Any] = {
    "full_name": "Svoboda Matyáš, 6.B",
    "user_type": "parents",
    "user_type_text": "rodič",
    "school_class": {"id": "1W", "abbrev": "6.B", "name": ""},
    "school_organization_name": "Testovací škola",
    "school_type": "BasicSchool",
    "study_year": 6,
    "enabled_modules": [
        {"module": "Marks", "rights": ["ShowMarks"]},
        {"module": "Payments", "rights": []},
        {"module": "AccessSystem", "rights": ["CanShowStudentPresentAtSchool"]},
    ],
    "modules": {
        "Marks": ["ShowMarks"],
        "Payments": [],
        "AccessSystem": ["CanShowStudentPresentAtSchool"],
    },
}


class FakeUserClient:
    """Fake BakalariClient returning scripted profiles."""

    def __init__(self, profiles: list[dict[str, Any]]) -> None:
        """Store the profiles to return, one per call; the last one repeats."""
        self.profiles = list(profiles)

    async def async_get_user_info(self) -> dict[str, Any]:
        """Return the next profile."""
        if len(self.profiles) > 1:
            return self.profiles.pop(0)
        return self.profiles[0]


class FakePresenceClient:
    """Fake BakalariClient returning scripted presence flags."""

    def __init__(self, flags: list[bool | None]) -> None:
        """Store the flags to return, one per call; the last one repeats."""
        self.flags = list(flags)
        self.calls = 0

    async def async_get_student_at_school(self) -> bool | None:
        """Return the next flag."""
        self.calls += 1
        if len(self.flags) > 1:
            return self.flags.pop(0)
        return self.flags[0]


def _fake_hass(monkeypatch: pytest.MonkeyPatch) -> FakeHass:
    hass = FakeHass(asyncio.get_event_loop())
    ha_frame._hass.hass = hass  # pyright: ignore[]
    monkeypatch.setattr(ha_frame, "report_usage", lambda *a, **k: None)
    return hass


def _two_children() -> tuple[FakeConfigEntry, ChildrenIndex]:
    entry = FakeConfigEntry(
        entry_id="entry-user",
        options={
            CONF_CHILDREN: {
                "c1": _make_child_options("srv", "u1", name="Ann"),
                "c2": _make_child_options("srv", "u2", name="Bob"),
            }
        },
    )
    return entry, ChildrenIndex.from_entry(entry)


# ------------------------------------------------------------ user coordinator


async def test_user_coordinator_unknown_profile(monkeypatch: pytest.MonkeyPatch):
    """Before the first fetch every lookup answers ``None`` (unknown)."""
    _fake_hass(monkeypatch)
    entry, children = _two_children()
    coord = BakalariUserCoordinator(_fake_hass(monkeypatch), entry, children, {})  # pyright: ignore[]

    assert coord.modules("srv|u1") is None
    assert coord.has_module("srv|u1", "Marks") is None
    assert coord.has_right("srv|u1", "AccessSystem", "x") is None
    assert coord.select_user("srv|u1") == {}
    assert coord.select_user(None) == {}


async def test_user_coordinator_modules_and_rights(monkeypatch: pytest.MonkeyPatch):
    """Modules and rights are matched case-insensitively per child."""
    hass = _fake_hass(monkeypatch)
    entry, children = _two_children()
    legacy = {k: v for k, v in PROFILE.items() if k != "modules"}
    clients = {
        "srv|u1": FakeUserClient([PROFILE]),
        "srv|u2": FakeUserClient([legacy]),
    }
    coord = BakalariUserCoordinator(hass, entry, children, clients)  # pyright: ignore[]

    coord.data = await coord._async_update_data()

    assert coord.data["last_sync_ok"] is True
    assert coord.select_user(None)["full_name"] == "Svoboda Matyáš, 6.B"
    assert coord.select_user("srv|u2")["school_class"]["abbrev"] == "6.B"
    for ck in ("srv|u1", "srv|u2"):
        assert coord.modules(ck) == PROFILE["modules"]
        assert coord.has_module(ck, "Payments") is True
        assert coord.has_module(ck, "payments") is True
        assert coord.has_module(ck, "Komens") is False
        assert coord.has_right(ck, "accesssystem", "canshowstudentpresentatschool")
        assert coord.has_right(ck, "AccessSystem", "Other") is False
        assert coord.has_right(ck, "Payments", "Any") is False
        assert coord.has_right(ck, "Komens", "ShowReceivedMessages") is False
    # The cached profile is a copy; callers cannot corrupt the coordinator.
    coord.select_user("srv|u1")["full_name"] = "x"
    assert coord.select_user("srv|u1")["full_name"] == "Svoboda Matyáš, 6.B"


async def test_user_coordinator_failure_keeps_previous(
    monkeypatch: pytest.MonkeyPatch,
):
    """A failed fetch keeps the previous profile; failing at start raises."""
    hass = _fake_hass(monkeypatch)
    entry, children = _two_children()
    clients = {
        "srv|u1": FakeUserClient([PROFILE, {}]),
        "srv|u2": FakeUserClient([{}]),
    }
    coord = BakalariUserCoordinator(hass, entry, children, clients)  # pyright: ignore[]

    coord.data = await coord._async_update_data()
    assert coord.has_module("srv|u1", "Marks") is True
    assert coord.has_module("srv|u2", "Marks") is None
    assert coord.data["last_sync_ok"] is False

    coord.data = await coord._async_update_data()
    assert coord.has_module("srv|u1", "Marks") is True
    assert coord.data["last_sync_ok"] is False

    failing_clients = {"srv|u1": FakeUserClient([{}])}
    failing = BakalariUserCoordinator(hass, entry, children, failing_clients)  # pyright: ignore[]
    with pytest.raises(UpdateFailed):
        await failing._async_update_data()


# -------------------------------------------------------- presence coordinator


def _user_with(
    monkeypatch: pytest.MonkeyPatch, by_child: dict[str, dict[str, list[str]]]
) -> tuple[FakeHass, FakeConfigEntry, ChildrenIndex, BakalariUserCoordinator]:
    hass = _fake_hass(monkeypatch)
    entry, children = _two_children()
    user = BakalariUserCoordinator(hass, entry, children, {})  # pyright: ignore[]
    user.data = {
        "user_by_child": {ck: {"modules": mods} for ck, mods in by_child.items()},
        "last_sync_ok": True,
    }
    return hass, entry, children, user


async def test_presence_eligibility_needs_module_and_right(
    monkeypatch: pytest.MonkeyPatch,
):
    """Only children with AccessSystem and the presence right are eligible."""
    hass, entry, children, user = _user_with(
        monkeypatch,
        {
            "srv|u1": {"AccessSystem": ["CanShowStudentPresentAtSchool"]},
            "srv|u2": {"AccessSystem": []},
        },
    )
    coord = BakalariPresenceCoordinator(hass, entry, children, {}, user)  # pyright: ignore[]
    assert coord.is_enabled("srv|u1") is True
    assert coord.is_enabled("srv|u2") is False
    assert coord.is_enabled("srv|unknown") is False
    assert [c.key for c in coord.enabled_children()] == ["srv|u1"]

    # Without the user coordinator nobody is polled (fail closed).
    closed = BakalariPresenceCoordinator(hass, entry, children, {})  # pyright: ignore[]
    assert closed.enabled_children() == []


async def test_presence_polls_only_eligible_children(
    monkeypatch: pytest.MonkeyPatch,
):
    """Only eligible children are polled; failures keep the previous flag."""
    hass, entry, children, user = _user_with(
        monkeypatch,
        {
            "srv|u1": {"AccessSystem": ["CanShowStudentPresentAtSchool"]},
            "srv|u2": {"Marks": []},
        },
    )
    clients = {
        "srv|u1": FakePresenceClient([True, None, False]),
        "srv|u2": FakePresenceClient([True]),
    }
    coord = BakalariPresenceCoordinator(hass, entry, children, clients, user)  # pyright: ignore[]

    coord.data = await coord._async_update_data()
    assert coord.data == {"at_school_by_child": {"srv|u1": True}, "last_sync_ok": True}
    assert clients["srv|u2"].calls == 0
    assert coord.select_at_school("srv|u1") is True
    assert coord.select_at_school(None) is True
    assert coord.select_at_school("srv|u2") is None

    coord.data = await coord._async_update_data()
    assert coord.select_at_school("srv|u1") is True
    assert coord.data["last_sync_ok"] is False

    coord.data = await coord._async_update_data()
    assert coord.select_at_school("srv|u1") is False
    assert coord.data["last_sync_ok"] is True
    assert clients["srv|u1"].calls == 3


async def test_revoked_right_drops_the_stale_snapshot(
    monkeypatch: pytest.MonkeyPatch,
):
    """A child that loses the module no longer publishes its last snapshot."""
    hass, entry, children, user = _user_with(
        monkeypatch,
        {"srv|u1": {"AccessSystem": ["CanShowStudentPresentAtSchool"]}},
    )
    clients = {"srv|u1": FakePresenceClient([True])}
    coord = BakalariPresenceCoordinator(hass, entry, children, clients, user)  # pyright: ignore[]
    coord.data = await coord._async_update_data()
    assert coord.select_at_school("srv|u1") is True

    user.data = {
        "user_by_child": {"srv|u1": {"modules": {"AccessSystem": []}}},
        "last_sync_ok": True,
    }
    coord.data = await coord._async_update_data()
    assert coord.data == {"at_school_by_child": {}, "last_sync_ok": True}
    assert coord.select_at_school("srv|u1") is None
    assert clients["srv|u1"].calls == 1


async def test_eligibility_signature_tracks_modules_and_rights(
    monkeypatch: pytest.MonkeyPatch,
):
    """The signature is None without a profile and changes with modules or rights."""
    hass = _fake_hass(monkeypatch)
    entry, children = _two_children()
    coord = BakalariUserCoordinator(hass, entry, children, {})  # pyright: ignore[]
    assert coord.eligibility_signature() is None

    coord.data = {"user_by_child": {"srv|u1": {"modules": {"Marks": ["ShowMarks"]}}}}
    first = coord.eligibility_signature()
    assert first == (("srv|u1", (("Marks", ("ShowMarks",)),)),)

    coord.data = {"user_by_child": {"srv|u1": {"modules": {"Marks": []}}}}
    assert coord.eligibility_signature() != first
    coord.data = {"user_by_child": {"srv|u1": {"modules": {"Marks": ["ShowMarks"]}}}}
    assert coord.eligibility_signature() == first


# --------------------------------------------------------------- end to end


@pytest.mark.usefixtures("enable_custom_integrations", "fake_api")
async def test_profile_sensor_attributes(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """The profile sensor has the class as state and the documented attributes."""
    fakes.PAYLOADS["user"] = fakes.user_payload(
        {"Module": "AccessSystem", "Rights": ["CanShowStudentPresentAtSchool"]}
    )
    fakes.PAYLOADS["student_at_school"] = False
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    user = next(
        s for s in hass.states.async_all("sensor") if s.entity_id.endswith("zak_matyas")
    )
    assert user.state == "6.B"
    attrs = dict(user.attributes)
    assert attrs.pop("friendly_name").endswith("Žák - Matyas")
    assert attrs.pop("icon") == "mdi:account-school"
    assert attrs == {
        "child_key": CHILD_KEY,
        "full_name": "Svoboda Matyáš, 6.B",
        "user_type": "parents",
        "user_type_text": "rodič",
        "class_abbrev": "6.B",
        "class_name": "",
        "study_year": 6,
        "school": "Testovací škola",
        "school_type": "BasicSchool",
        "modules": {
            "Komens": ["ShowReceivedMessages"],
            "Absence": ["ShowAbsence"],
            "Events": ["ShowEvents"],
            "Marks": ["ShowMarks"],
            "Timetable": ["ShowTimetable"],
            "Substitutions": ["ShowSubstitutions"],
            "Subjects": ["ShowSubjects"],
            "Homeworks": ["ShowHomeworks"],
            "AccessSystem": ["CanShowStudentPresentAtSchool"],
        },
        "last_sync_ok": True,
    }


@pytest.mark.usefixtures("enable_custom_integrations", "fake_api")
async def test_presence_binary_sensor(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """The presence sensor follows the access system and survives a failure."""
    fakes.PAYLOADS["user"] = fakes.user_payload(
        {"Module": "AccessSystem", "Rights": ["CanShowStudentPresentAtSchool"]}
    )
    fakes.PAYLOADS["student_at_school"] = False
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    (state,) = hass.states.async_all("binary_sensor")
    assert (
        state.entity_id
        == "binary_sensor.bakalari_matyas_svoboda_school_ve_skole_matyas"
    )
    assert state.state == "off"
    attrs = dict(state.attributes)
    assert attrs.pop("friendly_name").endswith("Ve škole - Matyas")
    assert attrs.pop("icon") == "mdi:school"
    assert attrs == {
        "device_class": "presence",
        "child_key": CHILD_KEY,
        "last_sync_ok": True,
    }

    fakes.PAYLOADS["student_at_school"] = True
    await hass.services.async_call(DOMAIN, "refresh_presence", {}, blocking=True)
    await hass.async_block_till_done()
    state = hass.states.get(state.entity_id)
    assert state is not None
    assert state.state == "on"

    # The access system is unreachable: keep the last flag, flag the sync.
    fakes.PAYLOADS["student_at_school"] = None
    await hass.services.async_call(DOMAIN, "refresh_presence", {}, blocking=True)
    await hass.async_block_till_done()
    state = hass.states.get(state.entity_id)
    assert state is not None
    assert state.state == "on"
    assert state.attributes["last_sync_ok"] is False


@pytest.mark.usefixtures("enable_custom_integrations", "fake_api")
async def test_optional_refresh_services_fail_without_module(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """refresh_presence and refresh_payments refuse when no school has the module."""
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    for service in ("refresh_presence", "refresh_payments"):
        with pytest.raises(Exception, match="není u žádného dítěte dostupný"):
            await hass.services.async_call(DOMAIN, service, {}, blocking=True)
