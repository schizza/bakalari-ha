"""User coordinator: profile, enabled modules and rights per child.

The school server reports in ``/api/3/user`` which Bakaláři modules it
enables (``EnabledModules``).  Other coordinators ask this one whether a child
has a module before polling it, so schools without, say, the class fund never
get class fund requests or entities.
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
from .children import ChildrenIndex
from .const import DEFAULT_SCAN_INTERVAL, DOMAIN

_LOGGER = logging.getLogger(__name__)

# The profile and the module list change about once a school year.
CONF_SCAN_INTERVAL_USER = "scan_interval_user"
USER_DEFAULT_SCAN_INTERVAL = 24 * 3600


class BakalariUserCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Coordinator fetching the user profile per child.

    ``data`` has the shape::

        {
            "user_by_child": {child_key: UserInfo.as_dict()},
            "last_sync_ok": bool,
        }

    ``UserInfo.as_dict()`` carries ``full_name``, ``user_type``,
    ``user_type_text``, ``school_class`` (``id``, ``abbrev``, ``name``),
    ``school_organization_name``, ``school_type``, ``study_year``,
    ``enabled_modules`` (list of ``{"module", "rights"}``) and ``modules``
    (``{module: [rights]}``).
    """

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        children: ChildrenIndex,
        clients: dict[str, BakalariClient],
    ) -> None:
        """Initialize the user coordinator."""
        self.hass = hass
        self.entry = entry
        self.children_index: ChildrenIndex = children
        self._clients: dict[str, BakalariClient] = clients

        base = int(
            entry.options.get(CONF_SCAN_INTERVAL_USER, USER_DEFAULT_SCAN_INTERVAL)
            or DEFAULT_SCAN_INTERVAL
        )
        jittered = int(base * (0.9 + 0.2 * random()))

        super().__init__(
            hass=hass,
            logger=_LOGGER,
            name=f"{DOMAIN} user coordinator ({entry.entry_id})",
            update_interval=timedelta(seconds=jittered),
        )

    # -------- Public API --------

    def select_user(self, child_key: str | None) -> dict[str, Any]:
        """Return the cached profile of a child (empty when unknown)."""
        children = self.children_index.children
        ck = child_key or (children[0].key if children else "")
        return dict(((self.data or {}).get("user_by_child") or {}).get(ck) or {})

    def modules(self, child_key: str) -> dict[str, list[str]] | None:
        """Return ``{module: [rights]}`` of a child, ``None`` when not fetched yet."""
        user = ((self.data or {}).get("user_by_child") or {}).get(child_key)
        if not user:
            return None
        modules = user.get("modules")
        if isinstance(modules, dict):
            return {str(k): list(v or []) for k, v in modules.items()}
        return {
            str(m.get("module")): list(m.get("rights") or [])
            for m in user.get("enabled_modules") or []
            if isinstance(m, dict) and m.get("module")
        }

    def has_module(self, child_key: str, module: str) -> bool | None:
        """Return whether the school enables ``module`` for the child.

        ``None`` when the profile has not been fetched, so callers can decide
        between fail-open and fail-closed.
        """
        modules = self.modules(child_key)
        if modules is None:
            return None
        wanted = module.casefold()
        return any(name.casefold() == wanted for name in modules)

    def has_right(self, child_key: str, module: str, right: str) -> bool | None:
        """Return whether the child has ``right`` in ``module`` (``None`` when unknown)."""
        modules = self.modules(child_key)
        if modules is None:
            return None
        wanted_module = module.casefold()
        wanted_right = right.casefold()
        for name, rights in modules.items():
            if name.casefold() == wanted_module:
                return any(r.casefold() == wanted_right for r in rights)
        return False

    def eligibility_signature(
        self,
    ) -> tuple[tuple[str, tuple[tuple[str, tuple[str, ...]], ...]], ...] | None:
        """Return a hashable summary of the modules and rights of every child.

        ``None`` while no profile was fetched at all. Setup decides on the
        optional coordinators and entities from this summary, so a change
        (a profile arriving after a transient failure, a module switched on
        or off at the school) is a reason to reload the entry.
        """
        by_child = (self.data or {}).get("user_by_child") or {}
        if not by_child:
            return None
        signature = []
        for child in self.children_index.children:
            modules = self.modules(child.key)
            if modules is None:
                continue
            signature.append(
                (
                    child.key,
                    tuple(
                        (name, tuple(sorted(rights)))
                        for name, rights in sorted(modules.items())
                    ),
                )
            )
        return tuple(signature)

    # -------- Update lifecycle --------

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch the profile of each child, keeping the previous one on failure."""
        previous: dict[str, Any] = dict((self.data or {}).get("user_by_child") or {})
        by_child: dict[str, Any] = dict(previous)
        failures = 0

        for child in self.children_index.children:
            client = self._clients.get(child.key)
            profile = await client.async_get_user_info() if client else {}
            if not profile:
                failures += 1
                continue
            by_child[child.key] = profile
            _LOGGER.debug(
                "[class=%s module=%s] User info fetched for child=%s (type=%s, modules=%s)",
                self.__class__.__name__,
                __name__,
                child.key,
                profile.get("user_type"),
                sorted(self.modules(child.key) or profile.get("modules") or {}),
            )

        children = self.children_index.children
        if children and failures == len(children) and not previous:
            msg = "User info refresh failed for all children"
            raise UpdateFailed(msg)

        return {"user_by_child": by_child, "last_sync_ok": failures == 0}
