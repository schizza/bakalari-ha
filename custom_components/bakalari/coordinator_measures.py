"""Measures coordinator for Bakalari.

Pedagogical measures, praises and reprimands, newest first (``MeasureList.json()``).
A measure the coordinator has not seen before fires ``bakalari_new_measure``.
The seen set is seeded on the first fetch after start, so a restart does not
replay the whole study as new measures.
"""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.core import callback

from .api import BakalariClient
from .const import MODULE_MARKS
from .coordinator_base import BakalariChildSnapshotCoordinator

_LOGGER = logging.getLogger(__name__)

CONF_SCAN_INTERVAL_MEASURES = "scan_interval_measures"
MEASURES_DEFAULT_SCAN_INTERVAL = 86400

EVENT_NEW_MEASURE = "bakalari_new_measure"

MeasureKey = tuple[str, str, str, str, str]


def measure_key(measure: dict[str, Any]) -> MeasureKey:
    """Return the identity of a measure.

    The endpoint has no id, so a measure is identified by its school year,
    semester, type, date and text.
    """
    return (
        str(measure.get("school_year") or ""),
        str(measure.get("semester") or ""),
        str(measure.get("type_id") or ""),
        str(measure.get("date") or ""),
        str(measure.get("text") or ""),
    )


class BakalariMeasuresCoordinator(BakalariChildSnapshotCoordinator):
    """Coordinator fetching the measures snapshot per child.

    ``data["measures_by_child"]`` maps ``child_key`` to the snapshot.
    """

    module_name = "measures"
    required_module = MODULE_MARKS
    require_module_confirmation = False
    data_key = "measures_by_child"
    conf_scan_interval = CONF_SCAN_INTERVAL_MEASURES
    default_scan_interval = MEASURES_DEFAULT_SCAN_INTERVAL

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        """Initialize the coordinator with an empty seen cache."""
        super().__init__(*args, **kwargs)
        # Measures already announced per child, seeded on the first fetch.
        self._seen: dict[str, set[MeasureKey]] = {}

    async def _fetch_child(self, client: BakalariClient) -> list[dict[str, Any]] | None:
        """Fetch the measures snapshot of one child, ``None`` on failure."""
        snapshot = await client.async_get_measures()
        if snapshot is None:
            return None
        return snapshot

    def select_measures(self, child_key: str | None) -> list[dict[str, Any]]:
        """Return the cached measures snapshot of a child (empty when unknown)."""
        snapshot = self.select(child_key)
        return snapshot if snapshot is not None else []

    def _on_snapshot(self, child_key: str, previous: Any, snapshot: Any) -> None:
        """Fire ``bakalari_new_measure`` for every measure not seen before."""
        items = [m for m in snapshot if isinstance(m, dict)]
        seen = self._seen.get(child_key)
        if seen is None or previous is None:
            # First fetch after start: remember, do not replay history.
            self._seen[child_key] = {measure_key(m) for m in items}
            return

        # The snapshot is newest first; announce oldest first so automations
        # see the measures in chronological order. Keys stay in the set even
        # when a measure drops out of a response, so it is never announced twice.
        for measure in reversed(items):
            key = measure_key(measure)
            if key in seen:
                continue
            seen.add(key)
            self._fire_new_measure_event(child_key, measure)

    @callback
    def _fire_new_measure_event(self, child_key: str, measure: dict[str, Any]) -> None:
        """Emit HA event for a new measure."""
        try:
            self.hass.bus.async_fire(
                EVENT_NEW_MEASURE,
                {"child_key": child_key, "measure": dict(measure)},
            )
        except Exception:  # noqa: BLE001
            _LOGGER.exception(
                "[class=%s module=%s] Failed to fire new measure event for child_key=%s",
                self.__class__.__name__,
                __name__,
                child_key,
            )
