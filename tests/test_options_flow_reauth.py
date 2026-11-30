"""Options flow: changing a child's school requires a fresh login on the new server."""

from collections.abc import Generator
from copy import deepcopy
from unittest.mock import AsyncMock, Mock, patch

from aiohttp import ClientError
from async_bakalari_api import Schools
from async_bakalari_api.datastructure import Credentials
from async_bakalari_api.exceptions import Ex
from homeassistant.config_entries import ConfigFlowResult
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
import voluptuous as vol

from custom_components.bakalari.const import (
    CONF_ACCESS_TOKEN,
    CONF_CHILDREN,
    CONF_CREDENTIALS,
    CONF_REFRESH_TOKEN,
    DOMAIN,
)
from custom_components.bakalari.options_flow import BakalariOptionsFlow

TOKENS = {CONF_ACCESS_TOKEN: "old-access", CONF_REFRESH_TOKEN: "old-refresh"}
CHILD = {
    "user_id": "child",
    "username": "user",
    "server": "https://old.example.com",
    "name": "Name",
    "surname": "Surname",
    "school": "Old school",
}
CHANGE_SCHOOL = "Změnit školu (aktuálně: Old school)"


def make_schools() -> Schools:
    """Two schools in Brno: the child's current one and the one it moves to."""
    schools = Schools()
    schools.append_school(
        name="Old school", api_point="https://old.example.com", town="Brno"
    )
    schools.append_school(
        name="New school", api_point="https://new.example.com", town="Brno"
    )
    return schools


@pytest.fixture
def entry(hass: HomeAssistant) -> MockConfigEntry:
    """Register an entry with one child and its tokens."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        data={CONF_CREDENTIALS: {"child": dict(TOKENS)}},
        options={CONF_CHILDREN: {"child": dict(CHILD)}, "scan_interval": 300},
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
def schedule(hass: HomeAssistant) -> Generator[Mock]:
    """Capture scheduled entry reloads so the integration is never set up."""
    with patch.object(hass.config_entries, "async_schedule_reload") as schedule:
        yield schedule


@pytest.fixture
def api() -> Generator[AsyncMock]:
    """Replace the library client and the shared session in the options flow."""
    api = AsyncMock()
    api.__aenter__.return_value = api
    api.first_login.return_value = Credentials(
        user_id="child-on-new-server",
        access_token="new-access",
        refresh_token="new-refresh",
    )
    with (
        patch(
            "custom_components.bakalari.options_flow.Bakalari", return_value=api
        ) as factory,
        patch(
            "custom_components.bakalari.options_flow.async_get_clientsession",
            return_value=Mock(name="session"),
        ),
    ):
        api.factory = factory
        yield api


async def start_school_change(
    hass: HomeAssistant, entry: MockConfigEntry, new_school: str = "New school"
) -> tuple[BakalariOptionsFlow, ConfigFlowResult]:
    """Walk the edit flow up to the login form for the new school."""
    flow = BakalariOptionsFlow(entry)
    flow.hass = hass
    flow.handler = entry.entry_id
    flow._schools = make_schools()
    flow._edit_index = "child"
    result = await flow.async_step_edit_child(
        {"name": "Name", "surname": "Surname", "username": "user", CHANGE_SCHOOL: True}
    )
    assert result.get("step_id") == "select_city"
    result = await flow.async_step_select_city({"city": "Brno"})
    assert result.get("step_id") == "select_school"
    result = await flow.async_step_select_school({"school": new_school})
    return flow, result


async def test_school_change_asks_for_login_before_saving(
    hass: HomeAssistant, entry: MockConfigEntry
):
    """Selecting a new school leads to the login form and changes nothing yet."""
    _, result = await start_school_change(hass, entry)
    assert result.get("type") == FlowResultType.FORM
    assert result.get("step_id") == "login"
    assert result.get("description_placeholders") == {"school": "New school"}
    assert entry.options[CONF_CHILDREN]["child"] == CHILD
    assert entry.data[CONF_CREDENTIALS]["child"] == TOKENS


async def test_login_on_new_server_saves_school_and_tokens(
    hass: HomeAssistant, entry: MockConfigEntry, api: AsyncMock, schedule: Mock
):
    """A successful login stores the new school, server, username and tokens."""
    flow, _ = await start_school_change(hass, entry)
    result = await flow.async_step_login({"username": "new-user", "password": "pw"})
    assert result.get("type") == FlowResultType.CREATE_ENTRY
    await hass.config_entries.options.async_finish_flow(flow, result)

    api.factory.assert_called_once()
    assert api.factory.call_args.args == ("https://new.example.com",)
    assert "session" in api.factory.call_args.kwargs
    api.first_login.assert_awaited_once_with("new-user", "pw")

    child = entry.options[CONF_CHILDREN]["child"]
    assert child["school"] == "New school"
    assert child["server"] == "https://new.example.com"
    assert child["username"] == "new-user"
    assert child["user_id"] == "child"
    assert CONF_ACCESS_TOKEN not in child
    assert entry.data[CONF_CREDENTIALS]["child"] == {
        CONF_ACCESS_TOKEN: "new-access",
        CONF_REFRESH_TOKEN: "new-refresh",
    }
    assert entry.options["scan_interval"] == 300
    assert flow._edit_school_for is None
    # The options changed, so the flow manager schedules the reload once.
    schedule.assert_called_once_with(entry.entry_id)


async def test_reselecting_same_school_still_reloads(
    hass: HomeAssistant, entry: MockConfigEntry, api: AsyncMock, schedule: Mock
):
    """Logging in again on the same server replaces tokens and forces a reload."""
    flow, _ = await start_school_change(hass, entry, new_school="Old school")
    result = await flow.async_step_login({"username": "user", "password": "pw"})
    await hass.config_entries.options.async_finish_flow(flow, result)
    assert entry.options[CONF_CHILDREN]["child"] == CHILD
    assert entry.data[CONF_CREDENTIALS]["child"][CONF_ACCESS_TOKEN] == "new-access"
    schedule.assert_called_once_with(entry.entry_id)


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (Ex.InvalidLogin("bad"), "invalid_login"),
        (ClientError("down"), "cannot_connect"),
    ],
)
async def test_failed_login_shows_error_and_keeps_entry(
    hass: HomeAssistant, entry: MockConfigEntry, api: AsyncMock, error, code
):
    """Wrong credentials or an unreachable server keep the form and the old data."""
    before = deepcopy(dict(entry.options)), deepcopy(dict(entry.data))
    flow, _ = await start_school_change(hass, entry)
    api.first_login.side_effect = error
    result = await flow.async_step_login({"username": "user", "password": "pw"})
    assert result.get("type") == FlowResultType.FORM
    assert result.get("step_id") == "login"
    assert result.get("errors") == {"base": code}
    assert result.get("description_placeholders") == {"school": "New school"}
    assert (dict(entry.options), dict(entry.data)) == before
    # The user can retry on the same form.
    api.first_login.side_effect = None
    result = await flow.async_step_login({"username": "user", "password": "pw"})
    assert result.get("type") == FlowResultType.CREATE_ENTRY


async def test_login_form_prefills_known_username(
    hass: HomeAssistant, entry: MockConfigEntry
):
    """The login form for an existing child offers the stored username."""
    _, result = await start_school_change(hass, entry)
    schema = result.get("data_schema")
    assert schema is not None
    markers = [
        key
        for key in schema.schema
        if isinstance(key, vol.Required) and key.schema == "username"
    ]
    assert len(markers) == 1
    default = markers[0].default
    assert callable(default)
    assert default() == "user"
