"""The integration is one hub for all children, so a second config entry is a misconfiguration."""

from __future__ import annotations

import json
from pathlib import Path

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.bakalari.const import (
    CONF_ACCESS_TOKEN,
    CONF_CHILDREN,
    CONF_CREDENTIALS,
    CONF_REFRESH_TOKEN,
    DOMAIN,
    ISSUE_MULTIPLE_CONFIG_ENTRIES,
)
from tests.fakes import PAYLOAD

MANIFEST = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "bakalari"
    / "manifest.json"
)


def _entry(hass: HomeAssistant, child_id: str, name: str) -> MockConfigEntry:
    """Config entry with one child, added to hass but not set up."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        title=name,
        data={
            CONF_CREDENTIALS: {
                child_id: {CONF_ACCESS_TOKEN: "a", CONF_REFRESH_TOKEN: "r"}
            }
        },
        options={
            CONF_CHILDREN: {
                child_id: {
                    "user_id": child_id,
                    "username": "user",
                    "server": "https://example.com",
                    "name": name,
                    "surname": "Svoboda",
                    "school": "School",
                }
            },
            "scan_interval": 900,
        },
    )
    entry.add_to_hass(hass)
    return entry


def _issue(hass: HomeAssistant) -> ir.IssueEntry | None:
    return ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_MULTIPLE_CONFIG_ENTRIES)


def test_manifest_allows_a_single_entry_only() -> None:
    """Home Assistant refuses a second entry based on this manifest flag."""
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert manifest["single_config_entry"] is True


async def test_config_flow_refuses_a_second_entry(
    hass: HomeAssistant, enable_custom_integrations: None, fake_api: None
) -> None:
    """Adding the integration again aborts before the user sees a form."""
    PAYLOAD.clear()
    PAYLOAD.update(
        {"PercentageThreshold": 0.18, "Absences": [], "AbsencesPerSubject": []}
    )
    first = _entry(hass, "child1", "Matyas")
    assert await hass.config_entries.async_setup(first.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result.get("type") is FlowResultType.ABORT
    assert result.get("reason") == "single_instance_allowed"


async def test_repair_issue_tracks_the_number_of_entries(
    hass: HomeAssistant, enable_custom_integrations: None, fake_api: None
) -> None:
    """Installs that already have two entries get a repair issue until one is removed."""
    PAYLOAD.clear()
    PAYLOAD.update(
        {"PercentageThreshold": 0.18, "Absences": [], "AbsencesPerSubject": []}
    )

    first = _entry(hass, "child1", "Matyas")
    assert await hass.config_entries.async_setup(first.entry_id)
    await hass.async_block_till_done()
    assert _issue(hass) is None

    second = _entry(hass, "child2", "Dominik")
    assert await hass.config_entries.async_setup(second.entry_id)
    await hass.async_block_till_done()
    issue = _issue(hass)
    assert issue is not None
    assert issue.severity is ir.IssueSeverity.WARNING
    assert issue.is_fixable is False
    assert issue.translation_key == ISSUE_MULTIPLE_CONFIG_ENTRIES
    assert issue.translation_placeholders == {"count": "2"}

    # Reloading one entry while both exist keeps the issue.
    assert await hass.config_entries.async_reload(first.entry_id)
    await hass.async_block_till_done()
    assert _issue(hass) is not None

    assert await hass.config_entries.async_remove(second.entry_id)
    await hass.async_block_till_done()
    assert _issue(hass) is None
