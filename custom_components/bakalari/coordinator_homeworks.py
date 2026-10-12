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
        self._first_refresh_done = False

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

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch homeworks for each configured child."""
        fetched: dict[str, tuple[list[dict[str, Any]], int]] = {}
        try:
            for child in self.children_index.children:
                client = self._clients.get(child.key)
                if client is None:
                    continue
                result = await client.async_get_homeworks(self._days_back)
                if result is None:
                    msg = f"Fetching homeworks failed for child {child.key}"
                    raise UpdateFailed(msg)  # noqa: TRY301
                items, count = result
                parsed = sorted(
                    (hw.as_dict() for hw in items),
                    key=lambda hw: hw.get("date_end") or "",
                )
                fetched[child.key] = (parsed, count)
        except UpdateFailed:
            raise
        except Exception as err:  # noqa: BLE001
            raise UpdateFailed(str(err)) from err

        # `_seen` must change only after every child was fetched successfully
        homeworks_by_child: dict[str, list[dict[str, Any]]] = {}
        active_count_by_child: dict[str, int] = {}
        for child_key, (parsed, count) in fetched.items():
            annotated: list[dict[str, Any]] = []
            for hw in parsed:
                key = (child_key, hw["id"])
                is_new = key not in self._seen
                if is_new:
                    self._seen.add(key)
                    # Fire events only for homeworks that appear after startup
                    if self._first_refresh_done:
                        self._fire_new_homework_event(child_key, hw)
                annotated.append({**hw, "is_new": is_new})

            homeworks_by_child[child_key] = annotated
            active_count_by_child[child_key] = count

        self._first_refresh_done = True
        return {
            "homeworks_by_child": homeworks_by_child,
            "active_count_by_child": active_count_by_child,
            "last_sync_ok": True,
        }

    @callback
    def _fire_new_homework_event(
        self, child_key: str, homework: dict[str, Any]
    ) -> None:
        """Emit HA event for a newly observed homework."""
        self.hass.bus.async_fire(
            "bakalari_new_homework", {"child_key": child_key, "homework": homework}
        )
