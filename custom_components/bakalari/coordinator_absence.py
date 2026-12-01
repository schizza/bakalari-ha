"""Absence coordinator for Bakalari with its own, longer update interval."""

from __future__ import annotations

from datetime import timedelta
import logging
from random import random
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import BakalariClient
from .children import ChildrenIndex
from .const import DEFAULT_SCAN_INTERVAL, DOMAIN

_LOGGER = logging.getLogger(__name__)

# Optional options key for absence polling. Absence changes a few times a day at
# most, so poll it less often than marks.
CONF_SCAN_INTERVAL_ABSENCE = "scan_interval_absence"
ABSENCE_DEFAULT_SCAN_INTERVAL = 3600

EVENT_NEW_ABSENCE = "bakalari_new_absence"

# Per-day counters compared when looking for changes.
_DAY_COUNTERS = (
    "unsolved",
    "ok",
    "missed",
    "late",
    "soon",
    "school",
    "distance_teaching",
)


class BakalariAbsenceCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Coordinator fetching the absence report per child.

    ``data`` has the shape::

        {
            "absence_by_child": {child_key: AbsenceReport.as_dict()},
            "last_sync_ok": bool,
        }

    Percentages inside the snapshot are fractions (0.18 means 18 %), as the
    library returns them. Sensors convert to percent.
    """

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        children: ChildrenIndex,
        clients: dict[str, BakalariClient],
    ) -> None:
        """Initialize the absence coordinator."""
        self.hass = hass
        self.entry = entry
        self.children_index: ChildrenIndex = children
        self._clients: dict[str, BakalariClient] = clients

        # Last seen per-day counters per child: child_key -> {iso date: counters}.
        # Seeded on the first successful fetch so a restart does not replay the
        # whole school year as "new" absence.
        self._seen_days: dict[str, dict[str, tuple[int, ...]]] = {}

        base = int(
            entry.options.get(CONF_SCAN_INTERVAL_ABSENCE, ABSENCE_DEFAULT_SCAN_INTERVAL)
            or DEFAULT_SCAN_INTERVAL
        )
        jittered = int(base * (0.9 + 0.2 * random()))

        super().__init__(
            hass=hass,
            logger=_LOGGER,
            name=f"{DOMAIN} absence coordinator ({entry.entry_id})",
            update_interval=timedelta(seconds=jittered),
        )

        _LOGGER.debug(
            "[class=%s module=%s] Absence coordinator initialized for entry_id=%s with %d child(ren). Interval=%ss",
            self.__class__.__name__,
            __name__,
            entry.entry_id,
            len(self.children_index.children),
            jittered,
        )

    # -------- Public API --------

    def get_client(self, child_key: str) -> BakalariClient | None:
        """Return a client for a given child."""
        client = self._clients.get(child_key)
        if client is None:
            _LOGGER.error(
                "[class=%s module=%s] Failed to get client for child %s",
                self.__class__.__name__,
                __name__,
                child_key,
                stacklevel=2,
            )
        return client

    def select_absence(self, child_key: str | None) -> dict[str, Any]:
        """Return the cached absence snapshot for a child (empty when unknown)."""
        children = self.children_index.children
        ck = child_key or (children[0].key if children else "")
        return dict((self.data or {}).get("absence_by_child", {}).get(ck) or {})

    # -------- Update lifecycle --------

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch the absence report for each configured child."""
        previous: dict[str, dict[str, Any]] = dict(
            (self.data or {}).get("absence_by_child", {})
        )
        absence_by_child: dict[str, dict[str, Any]] = {}
        all_ok = True

        try:
            for child in self.children_index.children:
                client = self.get_client(child.key)
                snapshot = await client.async_get_absence() if client else {}

                if not snapshot:
                    # The client logs the failure; keep the last good snapshot so
                    # the sensor does not flap to unknown on a transient error.
                    all_ok = False
                    if child.key in previous:
                        _LOGGER.debug(
                            "[class=%s module=%s] Absence fetch for child_key=%s returned nothing, keeping previous snapshot",
                            self.__class__.__name__,
                            __name__,
                            child.key,
                        )
                        absence_by_child[child.key] = previous[child.key]
                    continue

                absence_by_child[child.key] = snapshot
                _LOGGER.debug(
                    "[class=%s module=%s] Absence fetched for child=%s (days=%d, subjects=%d, percentage=%s)",
                    self.__class__.__name__,
                    __name__,
                    child.key,
                    len(snapshot.get("days") or []),
                    len(snapshot.get("subjects") or []),
                    snapshot.get("percentage"),
                )
                self._diff_and_fire(child.key, snapshot)
        except Exception as err:  # noqa: BLE001
            raise UpdateFailed(str(err)) from err

        return {"absence_by_child": absence_by_child, "last_sync_ok": all_ok}

    # -------- Helpers --------

    @staticmethod
    def _day_counters(day: dict[str, Any]) -> tuple[int, ...]:
        """Return the comparable counters of a day entry."""
        return tuple(int(day.get(key) or 0) for key in _DAY_COUNTERS)

    def _diff_and_fire(self, child_key: str, snapshot: dict[str, Any]) -> None:
        """Fire an event for every day whose counters changed since the last fetch."""
        current: dict[str, tuple[int, ...]] = {}
        days_by_date: dict[str, dict[str, Any]] = {}
        for day in snapshot.get("days") or []:
            day_date = str(day.get("date") or "")
            if not day_date:
                continue
            current[day_date] = self._day_counters(day)
            days_by_date[day_date] = day

        seen = self._seen_days.get(child_key)
        self._seen_days[child_key] = current
        if seen is None:
            # First fetch after start: remember, do not replay history.
            return

        for day_date, counters in current.items():
            before = seen.get(day_date)
            if before == counters:
                continue
            if not any(counters):
                # A new day with all zeros is a school day without absence.
                continue
            self._fire_new_absence_event(
                child_key,
                days_by_date[day_date],
                dict(zip(_DAY_COUNTERS, before, strict=True)) if before else None,
            )

    @callback
    def _fire_new_absence_event(
        self,
        child_key: str,
        day: dict[str, Any],
        previous: dict[str, int] | None,
    ) -> None:
        """Emit HA event for a changed absence day."""
        try:
            self.hass.bus.async_fire(
                EVENT_NEW_ABSENCE,
                {"child_key": child_key, "day": day, "previous": previous},
            )
        except Exception:  # noqa: BLE001
            _LOGGER.exception(
                "[class=%s module=%s] Failed to fire new absence event for child_key=%s",
                self.__class__.__name__,
                __name__,
                child_key,
            )
