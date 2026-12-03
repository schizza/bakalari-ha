"""To-do platform for Bakalari - homeworks per child (coordinator-backed)."""

from __future__ import annotations

from datetime import date
from typing import Any

from homeassistant import config_entries
from homeassistant.components.todo import TodoItem, TodoListEntity
from homeassistant.components.todo.const import TodoItemStatus, TodoListEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .children import Child
from .const import DOMAIN
from .coordinator_homeworks import BakalariHomeworksCoordinator
from .entity import BakalariEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: config_entries.ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Bakalari homework to-do lists from a config entry."""
    data = hass.data.get(DOMAIN, {}).get(entry.entry_id, {})
    coord: BakalariHomeworksCoordinator = data["homeworks"]
    async_add_entities(
        BakalariHomeworksTodoList(coord, child) for child in data["children"].children
    )


def homework_to_todo_item(hw: dict[str, Any]) -> TodoItem:
    """Convert a homework dict from the coordinator to a TodoItem."""
    subject = (hw.get("subject") or {}).get("name") or ""
    content = hw.get("content") or ""
    summary = f"{subject}: {content}" if subject and content else subject or content

    description_lines = []
    if teacher := (hw.get("teacher") or {}).get("name"):
        description_lines.append(teacher)
    if notice := hw.get("notice"):
        description_lines.append(notice)

    due = None
    if date_end := hw.get("date_end"):
        due = date.fromisoformat(date_end[:10])

    return TodoItem(
        uid=hw["id"],
        summary=summary,
        status=TodoItemStatus.COMPLETED
        if hw.get("finished")
        else TodoItemStatus.NEEDS_ACTION,
        due=due,
        description="\n".join(description_lines) or None,
    )


class BakalariHomeworksTodoList(BakalariEntity, TodoListEntity):
    """To-do list with child's homeworks."""

    _attr_icon = "mdi:book-open-variant"
    _attr_supported_features = TodoListEntityFeature.UPDATE_TODO_ITEM

    def __init__(self, coordinator: BakalariHomeworksCoordinator, child: Child) -> None:
        """Initialize the to-do list entity."""
        super().__init__(coordinator, child)
        self._attr_unique_id = (
            f"{coordinator.entry.entry_id}:{child.key}:homeworks_todo"
        )
        self._attr_name = f"Úkoly - {child.short_name}"

    @property
    def todo_items(self) -> list[TodoItem] | None:
        """Return homeworks as to-do items, or None before the first successful fetch."""
        coord: BakalariHomeworksCoordinator = self.coordinator  # pyright: ignore[reportAssignmentType]
        if not coord.has_snapshot(self.child.key):
            return None
        return [
            homework_to_todo_item(hw) for hw in coord.select_homeworks(self.child.key)
        ]

    async def async_update_todo_item(self, item: TodoItem) -> None:
        """Mark homework as finished or unfinished.

        Raises ServiceValidationError for any change other than the status.
        """
        current = next((i for i in self.todo_items or [] if i.uid == item.uid), None)
        if current is None:
            msg = f"Úkol {item.uid} nebyl nalezen."
            raise ServiceValidationError(msg)
        # Assist sends only uid, summary and status, so None means unchanged
        if (
            item.summary != current.summary
            or item.due not in (None, current.due)
            or item.description not in (None, current.description)
        ):
            msg = "U domácího úkolu lze změnit jen stav hotovo."
            raise ServiceValidationError(msg)
        if item.status is None or item.status == current.status:
            return

        coord: BakalariHomeworksCoordinator = self.coordinator  # pyright: ignore[reportAssignmentType]
        await coord.async_set_finished(
            self.child.key, str(item.uid), item.status == TodoItemStatus.COMPLETED
        )
