"""User (profile) sensor for Bakalari."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity

from .children import Child
from .coordinator_user import BakalariUserCoordinator
from .entity import BakalariEntity


class BakalariUserSensor(BakalariEntity, SensorEntity):
    """Profile of a child: class as the state, school and enabled modules as attributes."""

    _attr_icon = "mdi:account-school"

    def __init__(self, coordinator: BakalariUserCoordinator, child: Child) -> None:
        """Initialize the sensor for a specific child."""
        super().__init__(coordinator, child)
        self.coordinator = coordinator
        self._attr_unique_id = f"{coordinator.entry.entry_id}:{child.key}:user"
        self._attr_name = f"Žák - {child.short_name}"

    def _profile(self) -> dict[str, Any]:
        return self.coordinator.select_user(self.child.key)

    @property
    def native_value(self) -> str | None:
        """Return the class abbreviation (e.g. ``6.B``), None before the first fetch."""
        profile = self._profile()
        if not profile:
            return None
        school_class = profile.get("school_class") or {}
        return school_class.get("abbrev") or school_class.get("name") or None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the profile and the enabled modules for cards and templates."""
        profile = self._profile()
        school_class = profile.get("school_class") or {}
        return {
            "child_key": self.child.key,
            "full_name": profile.get("full_name"),
            "user_type": profile.get("user_type"),
            "user_type_text": profile.get("user_type_text"),
            "class_abbrev": school_class.get("abbrev"),
            "class_name": school_class.get("name"),
            "study_year": profile.get("study_year"),
            "school": profile.get("school_organization_name"),
            "school_type": profile.get("school_type"),
            "modules": self.coordinator.modules(self.child.key) or {},
            "last_sync_ok": bool((self.coordinator.data or {}).get("last_sync_ok")),
        }
