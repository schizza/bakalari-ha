"""Homeworks-specific coordinator for Bakalari API with independent update interval."""

from __future__ import annotations

from datetime import timedelta
import logging
from random import random
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import BakalariClient
from .children import ChildrenIndex
from .const import (
    CONF_HOMEWORKS_DAYS_BACK,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    HOMEWORKS_DEFAULT_DAYS_BACK,
    HOMEWORKS_MAX_DAYS_BACK,
)

_LOGGER = logging.getLogger(__name__)

CONF_SCAN_INTERVAL_HOMEWORKS = "scan_interval_homeworks"
HOMEWORKS_DEFAULT_SCAN_INTERVAL = 3600


class BakalariHomeworksCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Coordinator fetching homeworks per child at an independent interval."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        children: ChildrenIndex,
        clients: dict[str, BakalariClient],
    ) -> None:
        """Initialize the homeworks coordinator."""
        self.hass = hass
        self.entry = entry
        self.children_index: ChildrenIndex = children
        self._clients: dict[str, BakalariClient] = clients

        days_back = entry.options.get(CONF_HOMEWORKS_DAYS_BACK)
        self._days_back = (
            HOMEWORKS_DEFAULT_DAYS_BACK
            if days_back is None
            else min(HOMEWORKS_MAX_DAYS_BACK, max(0, int(days_back)))
        )
        self._seen: set[tuple[str, str]] = set()

        # Interval with jitter so we don't stampede servers
        base = int(
            entry.options.get(
                CONF_SCAN_INTERVAL_HOMEWORKS, HOMEWORKS_DEFAULT_SCAN_INTERVAL
            )
            or DEFAULT_SCAN_INTERVAL
        )
        jittered = int(base * (0.9 + 0.2 * random()))

        super().__init__(
            hass=hass,
            logger=_LOGGER,
            name=f"{DOMAIN} homeworks coordinator ({entry.entry_id})",
            update_interval=timedelta(seconds=jittered),
        )

        _LOGGER.debug(
            "[class=%s module=%s] Homeworks coordinator initialized for entry_id=%s with %d child(ren). Interval=%ss",
            self.__class__.__name__,
            __name__,
            entry.entry_id,
            len(self.children_index.children),
            jittered,
        )

    # -------- Public API --------

    def select_homeworks(
        self, child_key: str | None, limit: int | None = None
    ) -> list[dict[str, Any]]:
        """Return homeworks for a child sorted by due date.

        Without `child_key`, the first child is used.
        """
        children = self.children_index.children
        ck = child_key or (children[0].key if children else "")
        items: list[dict[str, Any]] = (self.data or {}).get(
            "homeworks_by_child", {}
        ).get(ck, []) or []
        if limit is not None and limit >= 0:
            return items[:limit]
        return items

    def has_snapshot(self, child_key: str) -> bool:
        """Return whether this child has had a successful homework fetch."""
        return child_key in (self.data or {}).get("homeworks_by_child", {})

    def select_active_count(self, child_key: str) -> int:
        """Return number of active unfinished homeworks as reported by the server."""
        return int(
            (self.data or {}).get("active_count_by_child", {}).get(child_key, 0) or 0
        )

    async def async_set_finished(
        self, child_key: str, homework_id: str, finished: bool
    ) -> None:
        """Mark homework as finished or unfinished and refresh data.

        Raises HomeAssistantError when the server rejects the change.
        """
        client = self._clients.get(child_key)
        if client is None or not await client.async_set_homework_finished(
            homework_id, finished
        ):
            msg = f"Nepodařilo se změnit stav úkolu {homework_id}."
            raise HomeAssistantError(msg)

        await self.async_refresh()

    # -------- Update lifecycle --------

    async def _fetch_child(self, child_key: str) -> tuple[list[dict[str, Any]], int]:
        """Fetch one child's homework sorted by due date."""
        client = self._clients.get(child_key)
        result = await client.async_get_homeworks(self._days_back) if client else None
        if result is None:
            msg = f"Fetching homeworks failed for child {child_key}"
            raise UpdateFailed(msg)
        items, count = result
        return sorted(
            (hw.as_dict() for hw in items), key=lambda hw: hw.get("date_end") or ""
        ), count

    async def _async_update_data(self) -> dict[str, Any]:
        """Refresh each child independently, retaining snapshots on partial failure."""
        previous = self.data or {}
        homeworks_by_child = dict(previous.get("homeworks_by_child", {}))
        active_count_by_child = dict(previous.get("active_count_by_child", {}))
        children = self.children_index.children
        failures = 0
        for child in children:
            child_key = child.key
            try:
                parsed, count = await self._fetch_child(child_key)
            except Exception as err:  # noqa: BLE001
                failures += 1
                _LOGGER.debug("Homework refresh failed for %s: %s", child_key, err)
                continue

            annotated: list[dict[str, Any]] = []
            for hw in parsed:
                key = (child_key, hw["id"])
                is_new = key not in self._seen
                if is_new:
                    self._seen.add(key)
                    if child_key in homeworks_by_child:
                        self._fire_new_homework_event(child_key, hw)
                annotated.append({**hw, "is_new": is_new})

            homeworks_by_child[child_key] = annotated
            active_count_by_child[child_key] = count

        if children and failures == len(children):
            msg = "Homework refresh failed for all children"
            raise UpdateFailed(msg)

        return {
            "homeworks_by_child": homeworks_by_child,
            "active_count_by_child": active_count_by_child,
            "last_sync_ok": failures == 0,
        }

    @callback
    def _fire_new_homework_event(
        self, child_key: str, homework: dict[str, Any]
    ) -> None:
        """Emit HA event for a newly observed homework."""
        self.hass.bus.async_fire(
            "bakalari_new_homework", {"child_key": child_key, "homework": homework}
        )
