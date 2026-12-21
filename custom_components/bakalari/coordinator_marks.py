"""Coordinator for Bakalari API."""

from __future__ import annotations

from datetime import date, datetime, timedelta
import logging
from random import random
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt

from .api import BakalariClient
from .children import Child, ChildrenIndex
from .const import (
    CONF_SCAN_INTERVAL,
    CONF_SCHOOL_YEAR_START_DAY,
    CONF_SCHOOL_YEAR_START_MONTH,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)
from .utils import school_year_bounds

_LOGGER = logging.getLogger(__name__)


class BakalariMarksCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Coordinator for Bakaláři marks – minimal data model for sensors."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        children_index: ChildrenIndex,
        clients: dict[str, BakalariClient],
    ) -> None:
        """Initialize the coordinator."""
        self.hass = hass
        self.entry = entry
        self.children_index: ChildrenIndex = children_index
        self.child_list = list(self.children_index.children)
        self._clients: dict[str, BakalariClient] = clients

        # Diff cache per child: set of (child_key, mark_id)
        self._seen: set[tuple[str, str]] = set()

        # Update interval with jitter (avoid stampedes)
        base = int(entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL))
        jittered = int(base * (0.9 + 0.2 * random()))
        update_interval = timedelta(seconds=jittered)

        super().__init__(
            hass=hass,
            logger=_LOGGER,
            name=f"{DOMAIN} coordinator ({entry.entry_id})",
            update_interval=update_interval,
        )

        _LOGGER.debug(
            "[class=%s module=%s] Marks coordinator ready (entry_id=%s, children=%d)",
            self.__class__.__name__,
            __name__,
            entry.entry_id,
            len(self.child_list),
        )

    def get_client(self, child_key: str) -> BakalariClient | None:
        """Return a client for a given child."""

        client = self._clients[child_key] or None
        if not client:
            _LOGGER.error(
                "[class=%s module=%s] Failed to get client for child %s",
                self.__class__.__name__,
                __name__,
                child_key,
                stacklevel=2,
            )
            return None
        return client

    # ---------- Public API for services / WebSocket ----------

    async def async_mark_seen(self, mark_id: str, child_key: str | None) -> None:
        """Mark a specific mark_id as seen for a given child."""
        ck = child_key or (self.child_list[0].key if self.child_list else "")
        if ck and mark_id:
            self._seen.add((ck, mark_id))

    def select_marks(self, child_key: str | None, limit: int) -> list[dict[str, Any]]:
        """Return last N marks for a child (already parsed/flattened)."""
        ck = child_key or (self.child_list[0].key if self.child_list else "")
        items: list[dict[str, Any]] = (self.data or {}).get("marks_by_child", {}).get(
            ck, []
        ) or []
        return items[: max(0, limit or 0)]

    # ---------- Update lifecycle ----------

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch and prepare marks for all children."""
        try:
            start_year, end_year = school_year_bounds(
                dt.now().date(),
                CONF_SCHOOL_YEAR_START_MONTH,
                CONF_SCHOOL_YEAR_START_DAY,
            )

            subjects_by_child: dict[str, dict[str, dict[str, Any]]] = {}
            marks_flat_by_child: dict[str, list[dict[str, Any]]] = {}
            summary: dict[str, dict[str, str]] = {}

            # Sequential fetch (can be parallelized if needed)
            for ch in self.child_list:
                raw = await self._fetch_child(ch, start_year, end_year)

                snap = raw.get("snapshot") or {}
                subjects_by_child[ch.key] = snap.get("subjects", {})
                marks_flat_by_child[ch.key] = snap.get("marks_flat", [])
                summary[ch.key] = raw.get("summary", {})

        except Exception as err:  # noqa: BLE001
            raise UpdateFailed(str(err)) from err
        else:
            # Compute is_new per mark (before firing events)
            annotated_marks_by_child: dict[str, list[dict[str, Any]]] = {}
            for ck, items in marks_flat_by_child.items():
                annotated: list[dict[str, Any]] = []
                for it in items or []:
                    mark_id = str(it.get("id") or "").strip()
                    is_new = bool(mark_id) and ((ck, mark_id) not in self._seen)
                    annotated.append({**it, "is_new": is_new})
                annotated_marks_by_child[ck] = annotated

            # Diff → fire events for new marks
            self._fire_new_events(marks_flat_by_child)

            return {
                "subjects_by_child": subjects_by_child,
                # Backward-compatible flat marks list expected by existing sensors
                "marks_by_child": annotated_marks_by_child,
                "marks_flat_by_child": marks_flat_by_child,
                "school_year": {
                    "start": start_year.isoformat(),
                    "end_exclusive": end_year.isoformat(),
                },
                "last_sync_ok": True,
                "summary": summary,
            }

    async def _fetch_child(
        self, child: Child, date_from: datetime | date, date_to: datetime | date
    ) -> dict[str, Any]:
        """Fetch raw marks for a specific child via BakalariClient."""

        client: BakalariClient | None = self.get_client(child.key)
        if client is None:
            return {}

        # Marks snapshot (subjects, grouped, flat)
        dt_from = (
            datetime.combine(date_from, datetime.min.time())
            if isinstance(date_from, date)
            else date_from
        )
        dt_to = (
            datetime.combine(date_to, datetime.min.time())
            if isinstance(date_to, date)
            else date_to
        )

        snapshot, all_marks_summary = await client.async_get_marks_snapshot(
            date_from=dt_from, date_to=dt_to, to_dict=True, order="desc"
        )
        _LOGGER.debug(
            "[class=%s module=%s] Marks fetched for child=%s (subjects=%d, marks=%d)",
            self.__class__.__name__,
            __name__,
            child.key,
            len(snapshot.get("subjects", {})),
            len(snapshot.get("marks_flat", [])),
        )

        return {
            "snapshot": snapshot,
            "summary": all_marks_summary,
        }

    async def async_what_if(
        self, child_key: str | None, subject_id: str, marks: list[tuple[str, int]]
    ) -> dict[str, Any]:
        """Return the server's what-if prediction for a subject of a child.

        ``marks`` are ``(mark_text, weight)`` pairs of the predicted marks.
        Raises ``HomeAssistantError`` when the child or subject is unknown or
        the server refused the request.
        """
        children = self.children_index.children
        ck = child_key or (children[0].key if children else "")
        client = self._clients.get(ck)
        if client is None:
            msg = f"Neznámé dítě: {ck}"
            raise HomeAssistantError(msg)
        subjects = (self.data or {}).get("subjects_by_child", {}).get(ck) or {}
        if subjects:
            # Some schools pad subject ids (" 1"); the sensors publish them
            # trimmed, so match on the trimmed form and send the server the id
            # exactly as it reported it.
            wanted = subject_id.strip()
            matched = next(
                (sid for sid in subjects if str(sid).strip() == wanted), None
            )
            if matched is None:
                msg = f"Neznámý předmět {subject_id!r} pro dítě {ck}"
                raise HomeAssistantError(msg)
            subject_id = str(matched)
        result = await client.async_what_if(subject_id, marks)
        if result is None:
            msg = "Předvídač se nepodařilo zavolat (škola ho může mít pro předmět vypnutý)."
            raise HomeAssistantError(msg)
        return result

    async def async_sign_marks(self, child_key, subjects: list[str]):
        """Sign all marks for a child."""
        client: BakalariClient | None = self.get_client(child_key)

        if not client:
            return

        try:
            await client.async_sign_marks(subjects)
        except Exception as err:
            raise HomeAssistantError from err

    # ---------- Event helpers ----------

    @callback
    def _fire_new_events(self, marks_by_child: dict[str, list[dict[str, Any]]]) -> None:
        """Emit HA events for newly observed marks."""
        if not marks_by_child:
            return

        bus = self.hass.bus
        for ck, items in marks_by_child.items():
            for it in items or []:
                mark_id = str(it.get("id") or "").strip()
                if not mark_id:
                    continue
                key = (ck, mark_id)
                if key in self._seen:
                    continue
                self._seen.add(key)
                bus.async_fire("bakalari_new_mark", {**it})
