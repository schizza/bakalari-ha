"""Tests for homeworks coordinator, to-do conversion and API client method."""

import asyncio
from dataclasses import replace
from datetime import date
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

from async_bakalari_api.homeworks import Homework, HomeworkEntity
from homeassistant.components.todo import TodoItem
from homeassistant.components.todo.const import TodoItemStatus
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import frame as ha_frame
from homeassistant.helpers.update_coordinator import UpdateFailed
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
import voluptuous as vol

import custom_components.bakalari.api as api_mod
from custom_components.bakalari.api import BakalariClient
from custom_components.bakalari.children import ChildrenIndex
from custom_components.bakalari.const import (
    CONF_CHILDREN,
    CONF_SERVER,
    CONF_USER_ID,
    DOMAIN,
)
from custom_components.bakalari.coordinator_homeworks import (
    BakalariHomeworksCoordinator,
)
from custom_components.bakalari.options_flow import BakalariOptionsFlow
from custom_components.bakalari.sensor_homeworks import BakalariHomeworksSensor
from custom_components.bakalari.todo import (
    BakalariHomeworksTodoList,
    homework_to_todo_item,
)


def make_homework(
    hw_id: str, due: str, *, finished: bool = False, notice: str = ""
) -> Homework:
    """Create a library Homework object."""
    return Homework(
        id=hw_id,
        date_start=None,
        date_end=api_mod.datetime.fromisoformat(f"{due}T00:00:00+02:00"),
        content=f"Úkol {hw_id}",
        notice=notice,
        finished=finished,
        done=False,
        closed=False,
        electronic=False,
        hour=1,
        school_class=None,
        group=None,
        subject=HomeworkEntity(id="10", abbrev="M", name="Matematika"),
        teacher=HomeworkEntity(id="T1", abbrev="Uč", name="Učitel Testovací"),
    )


class FakeBus:
    """Fake event bus capturing fired events."""

    def __init__(self) -> None:
        """Initialize the fake bus."""
        self.events: list[tuple[str, dict[str, Any]]] = []

    def async_fire(self, event_type: str, event_data: dict[str, Any]) -> None:
        """Record a fired event."""
        self.events.append((event_type, event_data))


class FakeClient:
    """Fake BakalariClient returning preconfigured homeworks."""

    def __init__(self) -> None:
        """Initialize the fake client."""
        self.homeworks: list[Homework] = []
        self.count = 0
        self.set_calls: list[tuple[str, bool]] = []
        self.days_back: int | None = None
        self.fail = False
        self.fetch_fails = False

    async def async_get_homeworks(
        self, days_back: int
    ) -> tuple[list[Homework], int] | None:
        """Return preconfigured homeworks and count, or None on a failed fetch."""
        self.days_back = days_back
        if self.fetch_fails:
            return None
        return list(self.homeworks), self.count

    async def async_set_homework_finished(
        self, homework_id: str, finished: bool
    ) -> bool:
        """Update the stored homework like the server would."""
        self.set_calls.append((homework_id, finished))
        if self.fail:
            return False
        self.homeworks = [
            replace(hw, finished=finished) if hw.id == homework_id else hw
            for hw in self.homeworks
        ]
        return True


def make_coordinator(
    monkeypatch: pytest.MonkeyPatch, second_client: FakeClient | None = None
):
    """Build a homeworks coordinator with fake clients."""
    hass = SimpleNamespace(loop=asyncio.get_event_loop(), bus=FakeBus())
    monkeypatch.setattr(ha_frame._hass, "hass", hass)
    monkeypatch.setattr(ha_frame, "report_usage", lambda *a, **k: None)

    entry = SimpleNamespace(
        entry_id="entry-1",
        domain="bakalari",
        options={
            CONF_CHILDREN: {
                "child1": {CONF_USER_ID: "u1", CONF_SERVER: "srv1", "name": "Dítě"}
            }
        },
    )
    if second_client is not None:
        entry.options[CONF_CHILDREN]["child2"] = {
            CONF_USER_ID: "u2",
            CONF_SERVER: "srv2",
        }
    children = ChildrenIndex.from_entry(entry)
    child_key = children.children[0].key
    client = FakeClient()
    clients = {child_key: client}
    if second_client is not None:
        clients[children.children[1].key] = second_client
    coord = BakalariHomeworksCoordinator(hass, entry, children, clients)  # pyright: ignore[]
    return coord, client, child_key, hass


@pytest.mark.asyncio
async def test_coordinator_sorts_and_fires_events_only_after_first_refresh(
    monkeypatch: pytest.MonkeyPatch,
):
    """Test sorting, active count and new homework events."""
    coord, client, child_key, hass = make_coordinator(monkeypatch)
    client.homeworks = [
        make_homework("HW2", "2026-10-07"),
        make_homework("HW1", "2026-10-02", finished=True),
    ]
    client.count = 1

    coord.data = await coord._async_update_data()

    items = coord.select_homeworks(child_key)
    assert [hw["id"] for hw in items] == ["HW1", "HW2"]
    assert all(hw["is_new"] for hw in items)
    assert coord.select_active_count(child_key) == 1
    assert client.days_back == 7
    assert coord.select_homeworks(child_key, limit=1)[0]["id"] == "HW1"
    assert hass.bus.events == []

    client.homeworks.append(make_homework("HW3", "2026-10-09"))
    coord.data = await coord._async_update_data()

    items = coord.select_homeworks(child_key)
    assert [(hw["id"], hw["is_new"]) for hw in items] == [
        ("HW1", False),
        ("HW2", False),
        ("HW3", True),
    ]
    assert len(hass.bus.events) == 1
    event_type, payload = hass.bus.events[0]
    assert event_type == "bakalari_new_homework"
    assert payload["child_key"] == child_key
    assert payload["homework"]["id"] == "HW3"


@pytest.mark.asyncio
async def test_coordinator_select_without_data(monkeypatch: pytest.MonkeyPatch):
    """Test selectors before the first refresh."""
    coord, _client, child_key, _hass = make_coordinator(monkeypatch)
    assert coord.select_homeworks(child_key) == []
    assert coord.select_active_count(child_key) == 0
    assert (
        BakalariHomeworksSensor(coord, coord.children_index.children[0]).native_value
        is None
    )


@pytest.mark.asyncio
async def test_coordinator_failed_fetch_raises_and_fires_no_events(
    monkeypatch: pytest.MonkeyPatch,
):
    """Test that a failed fetch raises and existing homeworks fire no events later."""
    coord, client, child_key, hass = make_coordinator(monkeypatch)
    client.homeworks = [make_homework("HW1", "2026-10-02")]

    client.fetch_fails = True
    with pytest.raises(UpdateFailed):
        await coord._async_update_data()

    client.fetch_fails = False
    coord.data = await coord._async_update_data()
    assert [hw["id"] for hw in coord.select_homeworks(child_key)] == ["HW1"]
    assert hass.bus.events == []

    client.fetch_fails = True
    with pytest.raises(UpdateFailed):
        await coord._async_update_data()
    assert [hw["id"] for hw in coord.select_homeworks(child_key)] == ["HW1"]


async def test_partial_refresh_and_recovery(monkeypatch: pytest.MonkeyPatch):
    """A school's outage affects only its own child's snapshot and events."""
    second = FakeClient()
    coord, first, first_key, hass = make_coordinator(monkeypatch, second)
    first_child = coord.children_index.children[0]
    sensor = BakalariHomeworksSensor(coord, first_child)
    todo = BakalariHomeworksTodoList(coord, first_child)

    first.fetch_fails = True
    second.homeworks = [make_homework("A", "2026-10-01")]
    second.count = 1
    coord.data = await coord._async_update_data()
    assert sensor.native_value is None
    assert todo.todo_items is None
    assert coord.data["last_sync_ok"] is False
    second_key = coord.children_index.children[1].key
    assert coord.select_active_count(second_key) == 1

    first.fetch_fails = False
    first.homeworks = [make_homework("B", "2026-10-02")]
    first.count = 1
    second.homeworks.append(make_homework("C", "2026-10-03"))
    coord.data = await coord._async_update_data()
    assert coord.data["last_sync_ok"] is True
    assert sensor.native_value == 1
    assert [(p["child_key"], p["homework"]["id"]) for _, p in hass.bus.events] == [
        (second_key, "C")
    ]

    with patch.object(first, "async_get_homeworks", side_effect=OSError("offline")):
        second.homeworks = []
        second.count = 0
        coord.data = await coord._async_update_data()
    assert coord.data["last_sync_ok"] is False
    assert coord.select_homeworks(second_key) == []
    assert coord.select_active_count(second_key) == 0
    assert sensor.native_value == 1
    assert [item.uid for item in todo.todo_items or []] == ["B"]

    first.homeworks.append(make_homework("D", "2026-10-04"))
    coord.data = await coord._async_update_data()
    assert [(p["child_key"], p["homework"]["id"]) for _, p in hass.bus.events] == [
        (second_key, "C"),
        (first_key, "D"),
    ]


@pytest.mark.asyncio
async def test_select_homeworks_defaults_to_first_child(
    monkeypatch: pytest.MonkeyPatch,
):
    """Test that a missing child key selects the first child."""
    coord, client, _child_key, _hass = make_coordinator(monkeypatch)
    client.homeworks = [make_homework("HW1", "2026-10-02")]
    coord.data = await coord._async_update_data()

    assert [hw["id"] for hw in coord.select_homeworks(None)] == ["HW1"]


@pytest.mark.parametrize(
    ("option", "expected"), [(None, 7), (-3, 0), ("14", 14), (800_000, 365)]
)
def test_days_back_option(monkeypatch: pytest.MonkeyPatch, option: Any, expected: int):
    """Test that a missing or out-of-range days back option is normalized."""
    coord, _client, _child_key, _hass = make_coordinator(monkeypatch)
    entry = SimpleNamespace(
        entry_id="entry-1",
        domain="bakalari",
        options={"homeworks_days_back": option},
    )
    other = BakalariHomeworksCoordinator(coord.hass, entry, coord.children_index, {})  # pyright: ignore[]
    assert other._days_back == expected


def test_homework_to_todo_item():
    """Test conversion of a homework dict to a TodoItem."""
    item = homework_to_todo_item(
        make_homework("HW1", "2026-10-07", notice="Přinést sešit").as_dict()
    )
    assert item.uid == "HW1"
    assert item.summary == "Matematika: Úkol HW1"
    assert item.status == TodoItemStatus.NEEDS_ACTION
    assert item.due == date(2026, 10, 7)
    assert item.description == "Učitel Testovací\nPřinést sešit"

    done = homework_to_todo_item(
        {"id": "HW2", "content": "Bez předmětu", "finished": True}
    )
    assert done.summary == "Bez předmětu"
    assert done.status == TodoItemStatus.COMPLETED
    assert done.due is None
    assert done.description is None

    no_content = homework_to_todo_item({"id": "HW3", "subject": {"name": "Fyzika"}})
    assert no_content.summary == "Fyzika"


@pytest.mark.asyncio
async def test_async_get_homeworks_date_range(
    monkeypatch: pytest.MonkeyPatch,
):
    """Test that the API client fetches from days back to the end of the school year."""
    calls: dict[str, Any] = {}

    class _FakeHomeworks:
        def __init__(self, lib: Any) -> None:
            calls["lib"] = lib

        async def fetch_homeworks(self, from_date=None, to_date=None):  # noqa: ANN001
            calls["from_date"] = from_date
            calls["to_date"] = to_date
            return [make_homework("HW1", "2026-10-07")]

        async def count_actual(self) -> int:
            return 1

    monkeypatch.setattr(api_mod, "Homeworks", _FakeHomeworks)
    monkeypatch.setattr(
        api_mod.dt_util, "now", lambda: api_mod.datetime(2026, 10, 6, 12, 0)
    )

    client = BakalariClient(hass=object(), entry=object(), child_id="c1")  # pyright: ignore[]
    lib = SimpleNamespace()

    async def _api_call_stub(*, callable_fn, **_kwargs):  # noqa: ANN001
        return await callable_fn(lib)

    monkeypatch.setattr(client, "_api_call", _api_call_stub)
    monkeypatch.setattr(client, "_save_tokens_if_changed", AsyncMock())

    result = await client.async_get_homeworks(7)
    assert result is not None
    items, count = result

    assert [hw.id for hw in items] == ["HW1"]
    assert count == 1
    assert calls["lib"] is lib
    assert calls["from_date"] == date(2026, 9, 29)
    assert calls["to_date"] == date(2027, 9, 1)


@pytest.mark.asyncio
async def test_coordinator_set_finished(monkeypatch: pytest.MonkeyPatch):
    """Test marking homework finished updates data and reports failures."""
    coord, client, child_key, _hass = make_coordinator(monkeypatch)
    client.homeworks = [make_homework("HW1", "2026-10-07")]
    refresh = AsyncMock()
    monkeypatch.setattr(coord, "async_refresh", refresh)

    await coord.async_set_finished(child_key, "HW1", True)
    await coord.async_set_finished(child_key, "HW1", False)
    assert client.set_calls == [("HW1", True), ("HW1", False)]
    assert refresh.await_count == 2

    client.fail = True
    with pytest.raises(HomeAssistantError):
        await coord.async_set_finished(child_key, "HW1", False)
    with pytest.raises(HomeAssistantError):
        await coord.async_set_finished("unknown-child", "HW1", True)


@pytest.mark.asyncio
async def test_todo_update_item(monkeypatch: pytest.MonkeyPatch):
    """Test that only status changes reach the server."""
    coord, client, _child_key, _hass = make_coordinator(monkeypatch)
    client.homeworks = [make_homework("HW1", "2026-10-07")]
    child = coord.children_index.children[0]
    assert BakalariHomeworksTodoList(coord, child).todo_items is None
    coord.data = await coord._async_update_data()

    async def _refresh() -> None:
        coord.data = await coord._async_update_data()

    monkeypatch.setattr(coord, "async_refresh", _refresh)
    entity = BakalariHomeworksTodoList(coord, coord.children_index.children[0])
    current = entity.todo_items[0]

    await entity.async_update_todo_item(
        replace(current, status=TodoItemStatus.COMPLETED)
    )
    assert client.set_calls == [("HW1", True)]
    assert entity.todo_items[0].status == TodoItemStatus.COMPLETED

    await entity.async_update_todo_item(entity.todo_items[0])
    assert len(client.set_calls) == 1

    await entity.async_update_todo_item(
        replace(entity.todo_items[0], status=TodoItemStatus.NEEDS_ACTION)
    )
    assert client.set_calls[-1] == ("HW1", False)
    assert entity.todo_items[0].status == TodoItemStatus.NEEDS_ACTION

    await entity.async_update_todo_item(replace(entity.todo_items[0], status=None))
    assert len(client.set_calls) == 2

    # Assist completes an item without due and description
    await entity.async_update_todo_item(
        TodoItem(uid="HW1", summary=current.summary, status=TodoItemStatus.COMPLETED)
    )
    assert client.set_calls.pop() == ("HW1", True)
    assert len(client.set_calls) == 2

    with pytest.raises(ServiceValidationError):
        await entity.async_update_todo_item(replace(current, summary="Jiný text"))
    with pytest.raises(ServiceValidationError):
        await entity.async_update_todo_item(replace(current, due=date(2026, 1, 1)))
    with pytest.raises(ServiceValidationError):
        await entity.async_update_todo_item(replace(current, description="Jiný"))
    with pytest.raises(ServiceValidationError):
        await entity.async_update_todo_item(TodoItem(uid="missing", summary="x"))
    assert len(client.set_calls) == 2


async def test_homeworks_settings(hass: HomeAssistant):
    """Saving zero days preserves other options and becomes the new form default."""
    options = {CONF_CHILDREN: {"child": {"name": "Jan"}}, "scan_interval": 300}
    entry = MockConfigEntry(domain=DOMAIN, options=options)
    entry.add_to_hass(hass)
    flow = BakalariOptionsFlow(entry)
    flow.hass = hass
    flow.handler = entry.entry_id
    form = await flow.async_step_homeworks()
    assert form.get("step_id") == "homeworks"
    schema = form.get("data_schema")
    assert schema is not None
    assert schema({}) == {"homeworks_days_back": 7}
    assert schema({"homeworks_days_back": 365}) == {"homeworks_days_back": 365}
    for invalid in (-1, 1.5, 366):
        with pytest.raises(vol.Invalid):
            schema({"homeworks_days_back": invalid})

    result = await flow.async_step_homeworks(schema({"homeworks_days_back": 0}))
    with patch.object(hass.config_entries, "async_schedule_reload") as reload_entry:
        await hass.config_entries.options.async_finish_flow(flow, result)
    reload_entry.assert_called_once_with(entry.entry_id)
    assert entry.options == {**options, "homeworks_days_back": 0}
    form = await flow.async_step_homeworks()
    schema = form.get("data_schema")
    assert schema is not None
    assert schema({}) == {"homeworks_days_back": 0}
