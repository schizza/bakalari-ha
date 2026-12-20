"""End-to-end setup of the modules added in 1.10 through a real config entry.

Checks the gating on the school's enabled modules: a full-featured school gets
every sensor, a school without a module gets no entity for it, and the class
fund and presence entities exist only when the school reports those modules.
"""

from __future__ import annotations

from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.bakalari.const import (
    CONF_ACCESS_TOKEN,
    CONF_CHILDREN,
    CONF_CREDENTIALS,
    CONF_REFRESH_TOKEN,
    DOMAIN,
)
from tests import fakes

CHILD = {
    "user_id": "child",
    "username": "user",
    "server": "https://example.com",
    "name": "Matyas",
    "surname": "Svoboda",
    "school": "School",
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
        options={CONF_CHILDREN: {"child": CHILD}},
    )
    entry.add_to_hass(hass)
    return entry


def _ids(hass: HomeAssistant, domain: str) -> set[str]:
    return {s.entity_id for s in hass.states.async_all(domain)}


@pytest.mark.usefixtures("enable_custom_integrations", "fake_api")
async def test_full_school_gets_every_module_sensor(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """A full-featured school gets every module sensor but no class fund or presence."""
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    sensors = _ids(hass, "sensor")
    for suffix in (
        "zak_matyas",
        "suplovani_matyas",
        "akce_matyas",
        "predmety_matyas",
        "vychovna_opatreni_matyas",
        "vysvedceni_matyas",
    ):
        assert any(s.endswith(suffix) for s in sensors), (suffix, sensors)
    assert not any("tridni_fond" in s for s in sensors)
    assert _ids(hass, "binary_sensor") == set()

    user = next(
        s for s in hass.states.async_all("sensor") if s.entity_id.endswith("zak_matyas")
    )
    assert user.state == "6.B"
    assert user.attributes["school"] == "Testovací škola"
    assert "Substitutions" in user.attributes["modules"]

    runtime = hass.data[DOMAIN][entry.entry_id]
    assert "payments" not in runtime
    assert "presence" not in runtime
    assert runtime["substitutions"].is_enabled("https://example.com|child")


@pytest.mark.usefixtures("enable_custom_integrations", "fake_api")
async def test_school_without_module_gets_no_entity(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """Modules the school does not enable produce no entities and no polling."""
    fakes.PAYLOADS["user"] = {
        **fakes.DEFAULT_USER_PAYLOAD,
        "EnabledModules": [
            {"Module": "Marks", "Rights": []},
            {"Module": "Events", "Rights": []},
        ],
    }
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    sensors = _ids(hass, "sensor")
    assert any(s.endswith("akce_matyas") for s in sensors)
    assert any(s.endswith("vysvedceni_matyas") for s in sensors)
    assert not any(s.endswith("suplovani_matyas") for s in sensors)
    assert not any(s.endswith("predmety_matyas") for s in sensors)

    runtime = hass.data[DOMAIN][entry.entry_id]
    assert runtime["substitutions"].enabled_children() == []
    assert runtime["substitutions"].data == {
        "substitutions_by_child": {},
        "last_sync_ok": True,
    }


@pytest.mark.usefixtures("enable_custom_integrations", "fake_api")
async def test_payments_and_presence_only_when_reported(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """Class fund and presence entities appear only for schools reporting them."""
    fakes.PAYLOADS["user"] = {
        **fakes.DEFAULT_USER_PAYLOAD,
        "EnabledModules": [
            *fakes.DEFAULT_USER_PAYLOAD["EnabledModules"],
            {"Module": "Payments", "Rights": []},
            {"Module": "AccessSystem", "Rights": ["CanShowStudentPresentAtSchool"]},
        ],
    }
    fakes.PAYLOADS["student_at_school"] = True
    fakes.PAYLOADS["payments_summary"] = {
        "StudentNameWithClass": "Svoboda Matyáš, 6.B",
        "Balance": 350.5,
        "Spent": 149.5,
    }
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    fund = next(
        s for s in hass.states.async_all("sensor") if "tridni_fond" in s.entity_id
    )
    assert fund.state == "350.5"
    assert fund.attributes["summary"]["spent"] == 149.5

    presence = hass.states.async_all("binary_sensor")
    assert len(presence) == 1
    assert presence[0].state == "on"
    assert presence[0].attributes["device_class"] == "presence"


@pytest.mark.usefixtures("enable_custom_integrations", "fake_api")
async def test_user_fetch_failure_falls_back_to_defaults(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """Without the profile, common modules are polled and the rare ones are not."""
    fakes.PAYLOADS["user"] = "garbage"  # parse fails -> client returns {}
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    runtime = hass.data[DOMAIN][entry.entry_id]
    assert runtime["user"].has_module("https://example.com|child", "Events") is None
    assert runtime["substitutions"].is_enabled("https://example.com|child")
    assert "payments" not in runtime
    assert "presence" not in runtime
    sensors = _ids(hass, "sensor")
    assert any(s.endswith("suplovani_matyas") for s in sensors)
    user = next(
        s for s in hass.states.async_all("sensor") if s.entity_id.endswith("zak_matyas")
    )
    # The user coordinator failed outright, so its sensor is unavailable.
    assert user.state == "unavailable"
