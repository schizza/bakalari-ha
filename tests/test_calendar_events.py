"""End-to-end test of the school events calendar through a real config entry."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.bakalari.const import DOMAIN
from tests import fakes

from .test_events import _server_event, entry, prague_tuesday, server_payload

__all__ = ["entry", "prague_tuesday"]


def _calendar_ids(hass: HomeAssistant) -> dict[str, str]:
    """Map 'rozvrh' / 'akce' to the calendar entity ids."""
    result: dict[str, str] = {}
    for state in hass.states.async_all("calendar"):
        for kind in ("rozvrh", "akce"):
            if state.entity_id.endswith(f"{kind}_matyas"):
                result[kind] = state.entity_id
    return result


async def _get_events(
    hass: HomeAssistant, entity_id: str, start: str, end: str
) -> list[dict[str, Any]]:
    response = await hass.services.async_call(
        "calendar",
        "get_events",
        {"entity_id": entity_id, "start_date_time": start, "end_date_time": end},
        blocking=True,
        return_response=True,
    )
    assert response is not None
    data: Any = response
    return list(data[entity_id]["events"])


@pytest.mark.usefixtures("enable_custom_integrations", "fake_api", "prague_tuesday")
async def test_calendar_entity_and_events(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """The calendar lists whole-day and timed occurrences and tracks the next one."""
    fakes.PAYLOADS["events"] = server_payload()

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    ids = _calendar_ids(hass)
    assert set(ids) == {"rozvrh", "akce"}
    state = hass.states.get(ids["akce"])
    assert state is not None
    assert state.attributes["friendly_name"].endswith("Akce - Matyas")
    assert state.attributes["icon"] == "mdi:calendar-star"
    # The whole-day project day is running right now.
    assert state.state == "on"
    assert state.attributes["message"] == "Projektový den"
    assert state.attributes["all_day"] is True
    assert state.attributes["start_time"] == "2026-03-10 00:00:00"
    assert state.attributes["end_time"] == "2026-03-11 00:00:00"
    assert state.attributes["description"] == (
        "Celodenní projekt o vodě.\nSvačinu s sebou\nškolní akce"
    )

    events = await _get_events(
        hass, ids["akce"], "2026-03-09T00:00:00+01:00", "2026-03-16T00:00:00+01:00"
    )
    assert events == [
        {
            "start": "2026-03-10",
            "end": "2026-03-11",
            "summary": "Projektový den",
            "description": "Celodenní projekt o vodě.\nSvačinu s sebou\nškolní akce",
        },
        {
            "start": "2026-03-10T07:00:00+01:00",
            "end": "2026-03-10T07:45:00+01:00",
            "summary": "Plavání",
            "description": "školní akce",
            "location": "bazén",
        },
        {
            "start": "2026-03-12T08:00:00+01:00",
            "end": "2026-03-12T10:45:00+01:00",
            "summary": "Plavání",
            "description": "školní akce",
            "location": "bazén",
        },
    ]

    # Past events stay in the calendar even though the sensor drops them.
    past = await _get_events(
        hass, ids["akce"], "2025-09-01T00:00:00+02:00", "2025-09-02T00:00:00+02:00"
    )
    assert [e["summary"] for e in past] == ["Zahájení školního roku"]
    assert past[0]["start"] == "2025-09-01"

    # The range filter is exclusive at both ends of the overlap test.
    assert (
        await _get_events(
            hass, ids["akce"], "2026-03-12T10:45:00+01:00", "2026-03-13T00:00:00+01:00"
        )
        == []
    )


@pytest.mark.usefixtures("enable_custom_integrations", "fake_api", "prague_tuesday")
async def test_calendar_follows_refresh_and_time(
    hass: HomeAssistant, entry: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """A refreshed snapshot rebuilds the cache; once today ends the next event moves."""
    fakes.PAYLOADS["events"] = server_payload()
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    entity_id = _calendar_ids(hass)["akce"]

    fakes.PAYLOADS["events"] = server_payload(
        [
            _server_event(
                "NEW",
                "Fotografování tříd",
                [(False, "2026-03-11T08:00:00+01:00", "2026-03-11T09:00:00+01:00")],
            )
        ]
    )
    await hass.services.async_call(DOMAIN, "refresh_events", {}, blocking=True)
    await hass.async_block_till_done()

    events = await _get_events(
        hass, entity_id, "2026-03-11T00:00:00+01:00", "2026-03-12T00:00:00+01:00"
    )
    assert [e["summary"] for e in events] == ["Fotografování tříd"]

    # The next morning the new event is the upcoming one.
    freezer.tick(timedelta(hours=23))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    state = hass.states.get(entity_id)
    assert state is not None
    assert state.state == "off"
    assert state.attributes["message"] == "Fotografování tříd"
    assert state.attributes["all_day"] is False
    assert state.attributes["start_time"] == "2026-03-11 08:00:00"


@pytest.mark.usefixtures("enable_custom_integrations", "fake_api", "prague_tuesday")
async def test_no_events_calendar_without_module(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """A school without the Events module gets the timetable calendar only."""
    fakes.PAYLOADS["user"] = {
        **fakes.DEFAULT_USER_PAYLOAD,
        "EnabledModules": [{"Module": "Timetable", "Rights": ["ShowTimetable"]}],
    }
    fakes.PAYLOADS["events"] = server_payload()

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert set(_calendar_ids(hass)) == {"rozvrh"}
