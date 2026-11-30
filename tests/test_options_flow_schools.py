"""Options flow: loading the school list with progress and refreshing it on demand."""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any
from unittest.mock import patch

from async_bakalari_api import Schools
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.bakalari.const import CONF_CHILDREN, CONF_CREDENTIALS, DOMAIN
from custom_components.bakalari.options_flow import (
    NOTICE_SCHOOLS_REFRESH_FAILED,
    NOTICE_SCHOOLS_UNAVAILABLE,
    BakalariOptionsFlow,
)
from custom_components.bakalari.schools_cache import SchoolsCache, SchoolsFetchError


def make_schools(*names: str) -> Schools:
    """Build a Schools instance with one school per name, all in Brno."""
    schools = Schools()
    for name in names:
        schools.append_school(
            name=name, api_point=f"https://{name.lower()}.example.com", town="Brno"
        )
    return schools


def names(schools: Schools | None) -> list[str]:
    """Return the school names held by the flow."""
    assert schools is not None
    return [school.name or "" for school in schools.school_list]


def slow(outcome: Schools | Exception) -> Callable[..., Awaitable[Schools]]:
    """Cache method that yields to the loop once, like a real network call.

    Home Assistant starts tasks eagerly, so a mock that finishes at once would
    skip the progress step entirely.
    """

    async def call(*_: Any, **__: Any) -> Schools:
        await asyncio.sleep(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    return call


@pytest.fixture
def flow(hass: HomeAssistant) -> BakalariOptionsFlow:
    """Options flow for an entry without children."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        data={CONF_CREDENTIALS: {}},
        options={CONF_CHILDREN: {}},
    )
    entry.add_to_hass(hass)
    flow = BakalariOptionsFlow(entry)
    flow.hass = hass
    flow.handler = entry.entry_id
    return flow


async def run_progress(
    flow: BakalariOptionsFlow,
    step: Callable[[], Awaitable[Any]],
    result: Any,
    action: str,
) -> Any:
    """Assert a progress result, wait for its task, re-enter the step, reach the menu."""
    assert result.get("type") == FlowResultType.SHOW_PROGRESS
    assert result.get("progress_action") == action
    # Wait without re-raising: a failed task is a valid outcome under test.
    await asyncio.wait([result["progress_task"]])
    done = await step()
    assert done.get("type") == FlowResultType.SHOW_PROGRESS_DONE
    assert done.get("step_id") == "init"
    return await flow.async_step_init()


async def test_init_loads_schools_behind_progress(flow: BakalariOptionsFlow):
    """The menu appears only after the school list has been loaded."""
    with patch.object(SchoolsCache, "async_get", slow(make_schools("A"))):
        menu = await run_progress(
            flow, flow.async_step_init, await flow.async_step_init(), "loading_schools"
        )
    assert menu.get("type") == FlowResultType.FORM
    assert menu.get("step_id") == "init"
    assert menu.get("description_placeholders") == {"notice": ""}
    assert names(flow._schools) == ["A"]
    # Re-entering the menu reuses the loaded list instead of loading again.
    with patch.object(SchoolsCache, "async_get", side_effect=AssertionError):
        again = await flow.async_step_init()
    assert again.get("type") == FlowResultType.FORM


async def test_init_without_any_schools_tells_the_user(flow: BakalariOptionsFlow):
    """No cache and no connection leaves the menu usable with an explanation."""
    with patch.object(SchoolsCache, "async_get", slow(SchoolsFetchError("offline"))):
        menu = await run_progress(
            flow, flow.async_step_init, await flow.async_step_init(), "loading_schools"
        )
    assert menu.get("type") == FlowResultType.FORM
    assert menu.get("description_placeholders") == {
        "notice": NOTICE_SCHOOLS_UNAVAILABLE
    }
    assert names(flow._schools) == []
    # The notice is shown once.
    again = await flow.async_step_init()
    assert again.get("description_placeholders") == {"notice": ""}


async def test_refresh_replaces_list_and_confirms(flow: BakalariOptionsFlow):
    """The manual refresh fetches a new list and reports how many schools it has."""
    flow._schools = make_schools("Old")
    with patch.object(SchoolsCache, "async_refresh", slow(make_schools("A", "B"))):
        menu = await run_progress(
            flow,
            flow.async_step_refresh_schools,
            await flow.async_step_init({"action": "refresh_schools"}),
            "refreshing_schools",
        )
    assert menu.get("type") == FlowResultType.FORM
    assert menu.get("description_placeholders") == {
        "notice": "Seznam škol byl obnoven ze serveru (2 škol)."
    }
    assert names(flow._schools) == ["A", "B"]


async def test_failed_refresh_keeps_current_list(flow: BakalariOptionsFlow):
    """A failed manual refresh keeps the list in use and says so."""
    flow._schools = make_schools("Old")
    with patch.object(
        SchoolsCache, "async_refresh", slow(SchoolsFetchError("offline"))
    ):
        menu = await run_progress(
            flow,
            flow.async_step_refresh_schools,
            await flow.async_step_init({"action": "refresh_schools"}),
            "refreshing_schools",
        )
    assert menu.get("description_placeholders") == {
        "notice": NOTICE_SCHOOLS_REFRESH_FAILED
    }
    assert names(flow._schools) == ["Old"]


async def test_failed_refresh_without_any_list_says_unavailable(
    flow: BakalariOptionsFlow,
):
    """With no list at all, a failed refresh must not claim a saved copy is in use."""
    flow._schools = Schools()
    with patch.object(
        SchoolsCache, "async_refresh", slow(SchoolsFetchError("offline"))
    ):
        menu = await run_progress(
            flow,
            flow.async_step_refresh_schools,
            await flow.async_step_init({"action": "refresh_schools"}),
            "refreshing_schools",
        )
    assert menu.get("description_placeholders") == {
        "notice": NOTICE_SCHOOLS_UNAVAILABLE
    }
    assert names(flow._schools) == []
