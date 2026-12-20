"""Shared base for the per-child snapshot coordinators added in 1.10.

Each module (substitutions, events, subjects, measures, final marks, payments)
fetches one snapshot per child.  The base class owns what they all share:

- the options-driven, jittered update interval,
- gating on the Bakaláři module the school enables (``/api/3/user``), so a
  school without a module is never polled for it,
- refreshing every child independently and keeping the previous snapshot
  of a child whose fetch failed,
- ``last_sync_ok`` and ``UpdateFailed`` only when every child failed.

Subclasses set the class attributes, implement ``_fetch_child`` and may
override ``_on_snapshot`` to diff and fire Home Assistant events.
"""

from __future__ import annotations

from datetime import timedelta
import logging
from random import random
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import BakalariClient
from .children import Child, ChildrenIndex
from .const import DEFAULT_SCAN_INTERVAL, DOMAIN
from .coordinator_user import BakalariUserCoordinator

_LOGGER = logging.getLogger(__name__)


class BakalariChildSnapshotCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Coordinator fetching one snapshot per child for a Bakaláři module.

    ``data`` has the shape::

        {
            "<data_key>": {child_key: snapshot},
            "last_sync_ok": bool,
        }

    where ``snapshot`` is whatever ``_fetch_child`` returns (a dict or a list).
    """

    #: Short name used in the coordinator name and in log lines.
    module_name: str = "module"
    #: Bakaláři module (``EnabledModules``) the data needs, ``None`` for always.
    required_module: str | None = None
    #: When True, unknown module state (user info not fetched) disables the
    #: module instead of enabling it. Use for modules most schools lack.
    require_module_confirmation: bool = False
    #: Key of the per-child snapshots inside ``data``.
    data_key: str = "snapshot_by_child"
    #: Options key and default for the polling interval in seconds.
    conf_scan_interval: str = "scan_interval"
    default_scan_interval: int = DEFAULT_SCAN_INTERVAL

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        children: ChildrenIndex,
        clients: dict[str, BakalariClient],
        user: BakalariUserCoordinator | None = None,
    ) -> None:
        """Initialize the coordinator."""
        self.hass = hass
        self.entry = entry
        self.children_index: ChildrenIndex = children
        self._clients: dict[str, BakalariClient] = clients
        self._user = user

        base = int(
            entry.options.get(self.conf_scan_interval, self.default_scan_interval)
            or self.default_scan_interval
        )
        jittered = int(base * (0.9 + 0.2 * random()))

        super().__init__(
            hass=hass,
            logger=_LOGGER,
            name=f"{DOMAIN} {self.module_name} coordinator ({entry.entry_id})",
            update_interval=timedelta(seconds=jittered),
        )

        _LOGGER.debug(
            "[class=%s module=%s] %s coordinator initialized for entry_id=%s with %d child(ren). Interval=%ss",
            self.__class__.__name__,
            __name__,
            self.module_name,
            entry.entry_id,
            len(self.children_index.children),
            jittered,
        )

    # -------- Public API --------

    def get_client(self, child_key: str) -> BakalariClient | None:
        """Return the API client of a child."""
        client = self._clients.get(child_key)
        if client is None:
            _LOGGER.error(
                "[class=%s module=%s] Failed to get client for child %s",
                self.__class__.__name__,
                __name__,
                child_key,
            )
        return client

    def is_enabled(self, child_key: str) -> bool:
        """Return whether the child's school enables the module of this coordinator."""
        if self.required_module is None or self._user is None:
            return True
        enabled = self._user.has_module(child_key, self.required_module)
        if enabled is None:
            return not self.require_module_confirmation
        return enabled

    def enabled_children(self) -> list[Child]:
        """Return the children whose school enables this module."""
        return [c for c in self.children_index.children if self.is_enabled(c.key)]

    def has_snapshot(self, child_key: str) -> bool:
        """Return True once a snapshot for the child was fetched."""
        return child_key in ((self.data or {}).get(self.data_key) or {})

    def select(self, child_key: str | None) -> Any:
        """Return the cached snapshot of a child (``None`` when unknown).

        Without ``child_key`` the first configured child is used.
        """
        children = self.children_index.children
        ck = child_key or (children[0].key if children else "")
        return ((self.data or {}).get(self.data_key) or {}).get(ck)

    # -------- Hooks for subclasses --------

    async def _fetch_child(self, client: BakalariClient) -> Any:
        """Fetch and return the snapshot of one child, ``None`` on failure."""
        raise NotImplementedError

    def _on_snapshot(self, child_key: str, previous: Any, snapshot: Any) -> None:
        """Handle a freshly fetched snapshot.

        ``previous`` is ``None`` on the first fetch after start, so a subclass
        can seed its "seen" cache without replaying history as new items.
        """

    # -------- Update lifecycle --------

    async def _async_update_data(self) -> dict[str, Any]:
        """Refresh each enabled child independently, keeping snapshots on failure."""
        previous: dict[str, Any] = dict((self.data or {}).get(self.data_key) or {})
        children = self.enabled_children()
        # A child whose school stopped enabling the module (or lost the right)
        # must not keep publishing its last successful snapshot.
        enabled_keys = {c.key for c in children}
        by_child: dict[str, Any] = {
            key: snap for key, snap in previous.items() if key in enabled_keys
        }
        failures = 0

        for child in children:
            client = self.get_client(child.key)
            snapshot = None
            if client is not None:
                try:
                    snapshot = await self._fetch_child(client)
                except Exception as err:  # noqa: BLE001
                    _LOGGER.debug(
                        "[class=%s module=%s] %s fetch for child_key=%s raised: %s",
                        self.__class__.__name__,
                        __name__,
                        self.module_name,
                        child.key,
                        err,
                    )
            if snapshot is None:
                # The client logs the failure; keep the last good snapshot so the
                # entities do not flap to unknown on a transient error.
                failures += 1
                continue

            by_child[child.key] = snapshot
            try:
                self._on_snapshot(child.key, previous.get(child.key), snapshot)
            except Exception:  # noqa: BLE001
                _LOGGER.exception(
                    "[class=%s module=%s] Post-processing of %s snapshot failed for child_key=%s",
                    self.__class__.__name__,
                    __name__,
                    self.module_name,
                    child.key,
                )

        if children and failures == len(children) and not previous:
            msg = f"{self.module_name} refresh failed for all children"
            raise UpdateFailed(msg)

        return {self.data_key: by_child, "last_sync_ok": failures == 0}
