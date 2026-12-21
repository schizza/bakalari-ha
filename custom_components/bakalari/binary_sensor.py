"""Binary sensor platform for Bakalari - presence of the student at school."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant import config_entries
from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .children import Child
from .const import DOMAIN
from .coordinator_presence import BakalariPresenceCoordinator
from .entity import BakalariEntity

_LOGGER = logging.getLogger(__name__)

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: config_entries.ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the presence binary sensors for the children whose school has them."""
    data = hass.data.get(DOMAIN, {}).get(entry.entry_id, {})
    coord: BakalariPresenceCoordinator | None = data.get("presence")
    if coord is None:
        return

    entities = [
        BakalariAtSchoolBinarySensor(coord, child) for child in coord.enabled_children()
    ]
    _LOGGER.debug(
        "[class=%s module=%s] Creating %d presence sensor(s)",
        async_setup_entry.__qualname__,
        __name__,
        len(entities),
    )
    async_add_entities(entities, update_before_add=True)


class BakalariAtSchoolBinarySensor(BakalariEntity, BinarySensorEntity):
    """Whether the student is at school according to the school's access system."""

    _attr_icon = "mdi:school"
    _attr_device_class = BinarySensorDeviceClass.PRESENCE

    def __init__(self, coordinator: BakalariPresenceCoordinator, child: Child) -> None:
        """Initialize the sensor for a specific child."""
        super().__init__(coordinator, child)
        self._attr_unique_id = f"{coordinator.entry.entry_id}:{child.key}:at_school"
        self._attr_name = f"Ve škole - {child.short_name}"

    @property
    def is_on(self) -> bool | None:
        """Return True while the student is at school, None before the first fetch."""
        coord: BakalariPresenceCoordinator = self.coordinator  # pyright: ignore[reportAssignmentType]
        return coord.select_at_school(self.child.key)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the child key for cards and automations."""
        coord: BakalariPresenceCoordinator = self.coordinator  # pyright: ignore[reportAssignmentType]
        return {
            "child_key": self.child.key,
            "last_sync_ok": bool((coord.data or {}).get("last_sync_ok")),
        }
