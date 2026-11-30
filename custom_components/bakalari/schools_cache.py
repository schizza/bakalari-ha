"""Cached list of Bakaláři schools shared by the config and options flows.

The list comes from sluzby.bakalari.cz and changes rarely, but it does change:
schools move to new servers and a stale entry makes a child silently return no
data. The list is therefore kept in Home Assistant storage together with the
time it was fetched, and it is refreshed when older than
SCHOOLS_CACHE_MAX_AGE or when the user asks for it.

Nothing here touches the filesystem or the network synchronously. Storage goes
through `Store`, the network through the shared Home Assistant aiohttp session.
"""

from __future__ import annotations

import asyncio
from dataclasses import asdict
import logging
from typing import Any, TypedDict

from async_bakalari_api import Bakalari, Schools
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import SCHOOLS_CACHE_FILE, SCHOOLS_CACHE_MAX_AGE, SCHOOLS_FETCH_TIMEOUT

_LOGGER = logging.getLogger(__name__)

STORAGE_VERSION = 2


class SchoolsCacheData(TypedDict):
    """Schools cache as stored in `.storage/schools_cache.json` (version 2).

    `fetched_at` is an ISO 8601 UTC timestamp, or None for a list migrated from
    version 1, which stored the bare list and therefore has no known age.
    """

    fetched_at: str | None
    schools: list[dict[str, str]]


class SchoolsFetchError(Exception):
    """The school list could not be fetched from sluzby.bakalari.cz."""


class SchoolsStore(Store[SchoolsCacheData]):
    """Storage for the schools cache with migration from the version 1 bare list."""

    async def _async_migrate_func(
        self, old_major_version: int, old_minor_version: int, old_data: Any
    ) -> SchoolsCacheData:
        """Wrap the version 1 bare list; without a timestamp it counts as expired."""

        if old_major_version > STORAGE_VERSION:
            raise NotImplementedError
        schools = old_data if isinstance(old_data, list) else []
        return {
            "fetched_at": None,
            "schools": [school for school in schools if isinstance(school, dict)],
        }


def _schools_from_data(data: SchoolsCacheData | None) -> Schools | None:
    """Build a Schools instance from stored data, None when there is nothing usable."""

    if not data:
        return None
    schools = Schools()
    for item in data.get("schools") or []:
        schools.append_school(
            name=item.get("name", ""),
            api_point=item.get("api_point", ""),
            town=item.get("town", ""),
        )
    return schools if schools.school_list else None


def _is_expired(data: SchoolsCacheData) -> bool:
    """Return True when the stored list is older than SCHOOLS_CACHE_MAX_AGE."""

    fetched_at = dt_util.parse_datetime(data.get("fetched_at") or "")
    if fetched_at is None:
        return True
    return dt_util.utcnow() - dt_util.as_utc(fetched_at) >= SCHOOLS_CACHE_MAX_AGE


class SchoolsCache:
    """Schools list backed by Home Assistant storage with a time-to-live."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize the cache for the given Home Assistant instance."""

        self._hass = hass
        self._store = SchoolsStore(hass, STORAGE_VERSION, SCHOOLS_CACHE_FILE)

    async def async_get(self, *, force_refresh: bool = False) -> Schools:
        """Return the schools, refreshing when the cache is missing, expired or forced.

        A failed refresh falls back to the cached list when there is one and
        raises SchoolsFetchError otherwise.
        """

        data = await self._store.async_load()
        cached = _schools_from_data(data)

        if cached is not None and not force_refresh and not _is_expired(data):  # type: ignore[arg-type]
            _LOGGER.debug(
                "Schools loaded from cache fetched at %s",
                data["fetched_at"],  # type: ignore[index]
            )
            return cached

        try:
            return await self.async_refresh()
        except SchoolsFetchError:
            if cached is None:
                raise
            _LOGGER.warning(
                "Schools could not be refreshed, using the cached list fetched at %s",
                data["fetched_at"],  # type: ignore[index]
            )
            return cached

    async def async_refresh(self) -> Schools:
        """Fetch the schools from sluzby.bakalari.cz and store them."""

        session = async_get_clientsession(self._hass)
        try:
            async with (
                asyncio.timeout(SCHOOLS_FETCH_TIMEOUT),
                Bakalari(session=session) as api,
            ):
                schools = await api.schools_list()
        except Exception as err:  # noqa: BLE001 - any failure means no fresh list
            _LOGGER.warning("Fetching the school list failed: %s", err)
            raise SchoolsFetchError(str(err)) from err

        if schools is None or not schools.school_list:
            raise SchoolsFetchError("the server returned no schools")
        if schools.failed_towns:
            # Some towns did not answer; the list is shorter than reality and must
            # not replace a complete cache for the next 30 days.
            raise SchoolsFetchError(
                f"incomplete school list, {len(schools.failed_towns)} towns failed"
            )

        await self._store.async_save(
            {
                "fetched_at": dt_util.utcnow().isoformat(),
                "schools": [asdict(school) for school in schools.school_list],
            }
        )
        _LOGGER.info("Schools saved to cache (%d schools)", len(schools.school_list))
        return schools
