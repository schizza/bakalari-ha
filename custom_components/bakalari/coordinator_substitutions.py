"""Substitutions coordinator for Bakalari.

Timetable changes (``SubstitutionReport.as_dict()``: ``date_from``, ``date_to``,
``changes``) for a rolling window of 14 days starting the day before yesterday,
so the horizon is 11 days ahead on every weekday.

The server sends no identifier for a change, so a change is identified by the
fields that make it unique in the timetable: day, hours, change type, subject
and description. A change seen for the first time fires
``bakalari_new_substitution``; the first fetch after start only seeds the
cache so a restart does not replay the whole window as new.
"""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback

from .api import BakalariClient
from .children import ChildrenIndex
from .const import MODULE_SUBSTITUTIONS
from .coordinator_base import BakalariChildSnapshotCoordinator
from .coordinator_user import BakalariUserCoordinator

_LOGGER = logging.getLogger(__name__)

CONF_SCAN_INTERVAL_SUBSTITUTIONS = "scan_interval_substitutions"
SUBSTITUTIONS_DEFAULT_SCAN_INTERVAL = 3600

EVENT_NEW_SUBSTITUTION = "bakalari_new_substitution"

ChangeKey = tuple[str, str, str, str, str]


def change_key(change: dict[str, Any]) -> ChangeKey:
    """Return the stable identity of a change (the server sends no id)."""
    return (
        str(change.get("day") or ""),
        str(change.get("hours") or ""),
        str(change.get("change_type") or ""),
        str(change.get("subject") or ""),
        str(change.get("description") or ""),
    )


class BakalariSubstitutionsCoordinator(BakalariChildSnapshotCoordinator):
    """Coordinator fetching the substitutions snapshot per child.

    ``data["substitutions_by_child"]`` maps ``child_key`` to the snapshot.
    """

    module_name = "substitutions"
    required_module = MODULE_SUBSTITUTIONS
    require_module_confirmation = False
    data_key = "substitutions_by_child"
    conf_scan_interval = CONF_SCAN_INTERVAL_SUBSTITUTIONS
    default_scan_interval = SUBSTITUTIONS_DEFAULT_SCAN_INTERVAL

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        children: ChildrenIndex,
        clients: dict[str, BakalariClient],
        user: BakalariUserCoordinator | None = None,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(hass, entry, children, clients, user)
        # Changes already reported per child. Seeded on the first fetch; keys
        # carry the day, so the set stays small over a school year.
        self._seen: dict[str, set[ChangeKey]] = {}

    async def _fetch_child(self, client: BakalariClient) -> dict[str, Any] | None:
        """Fetch the substitutions snapshot of one child, ``None`` on failure."""
        snapshot = await client.async_get_substitutions()
        if not snapshot:
            return None
        return snapshot

    def select_substitutions(self, child_key: str | None) -> dict[str, Any]:
        """Return the cached substitutions snapshot of a child (empty when unknown)."""
        snapshot = self.select(child_key)
        return snapshot if snapshot is not None else {}

    def _on_snapshot(
        self, child_key: str, previous: dict[str, Any] | None, snapshot: dict[str, Any]
    ) -> None:
        """Fire ``bakalari_new_substitution`` for every change not seen before."""
        changes: list[dict[str, Any]] = [
            c for c in (snapshot.get("changes") or []) if isinstance(c, dict)
        ]
        seen = self._seen.get(child_key)
        if seen is None:
            # First fetch after start: remember, do not replay history.
            self._seen[child_key] = {change_key(c) for c in changes}
            return

        for change in changes:
            key = change_key(change)
            if key in seen:
                continue
            seen.add(key)
            self._fire_new_substitution_event(child_key, change)

    @callback
    def _fire_new_substitution_event(
        self, child_key: str, change: dict[str, Any]
    ) -> None:
        """Emit the HA event for a newly observed change."""
        try:
            self.hass.bus.async_fire(
                EVENT_NEW_SUBSTITUTION, {"child_key": child_key, "change": change}
            )
        except Exception:  # noqa: BLE001
            _LOGGER.exception(
                "[class=%s module=%s] Failed to fire new substitution event for child_key=%s",
                self.__class__.__name__,
                __name__,
                child_key,
            )
