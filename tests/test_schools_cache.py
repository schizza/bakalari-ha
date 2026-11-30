"""Tests for the schools cache: TTL, fallback, forced refresh and v1 migration."""

import asyncio
from collections.abc import Generator
from datetime import timedelta
from typing import Any
from unittest.mock import AsyncMock, Mock, patch

from aiohttp import ClientError
from async_bakalari_api import Schools
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
import pytest

from custom_components.bakalari.const import SCHOOLS_CACHE_FILE
from custom_components.bakalari.schools_cache import SchoolsCache, SchoolsFetchError

OLD = {"name": "Old school", "api_point": "https://old.example.com", "town": "Brno"}


def make_schools(*names: str) -> Schools:
    """Build a Schools instance with one school per name, all in Brno."""
    schools = Schools()
    for name in names:
        schools.append_school(
            name=name, api_point=f"https://{name.lower()}.example.com", town="Brno"
        )
    return schools


def names(schools: Schools) -> list[str]:
    """Return the school names of a Schools instance."""
    return [school.name or "" for school in schools.school_list]


def stored(
    hass_storage: dict[str, Any],
    data: Any,
    *,
    version: int = 2,
) -> None:
    """Put a schools cache into mocked storage."""
    hass_storage[SCHOOLS_CACHE_FILE] = {
        "version": version,
        "minor_version": 1,
        "key": SCHOOLS_CACHE_FILE,
        "data": data,
    }


def fetched(age: timedelta) -> str:
    """Return an ISO timestamp this long ago."""
    return (dt_util.utcnow() - age).isoformat()


@pytest.fixture
def api() -> Generator[AsyncMock]:
    """Replace the library client and the shared session."""
    api = AsyncMock()
    api.__aenter__.return_value = api
    with (
        patch("custom_components.bakalari.schools_cache.Bakalari", return_value=api),
        patch(
            "custom_components.bakalari.schools_cache.async_get_clientsession",
            return_value=Mock(),
        ),
    ):
        yield api


async def test_no_cache_fetches_and_stores(
    hass: HomeAssistant, hass_storage: dict[str, Any], api: AsyncMock
):
    """Without a cache the list is fetched and stored with its timestamp."""
    api.schools_list.return_value = make_schools("New")
    schools = await SchoolsCache(hass).async_get()
    assert names(schools) == ["New"]
    saved = hass_storage[SCHOOLS_CACHE_FILE]
    assert saved["version"] == 2
    assert saved["data"]["schools"] == [
        {"name": "New", "api_point": "https://new.example.com", "town": "Brno"}
    ]
    assert dt_util.parse_datetime(saved["data"]["fetched_at"]) is not None


async def test_fresh_cache_is_used_without_network(
    hass: HomeAssistant, hass_storage: dict[str, Any], api: AsyncMock
):
    """A cache younger than the TTL is returned as is."""
    stored(hass_storage, {"fetched_at": fetched(timedelta(days=29)), "schools": [OLD]})
    schools = await SchoolsCache(hass).async_get()
    assert names(schools) == ["Old school"]
    api.schools_list.assert_not_called()


async def test_expired_cache_is_refreshed(
    hass: HomeAssistant, hass_storage: dict[str, Any], api: AsyncMock
):
    """A cache older than the TTL is replaced by a fresh list."""
    old_stamp = fetched(timedelta(days=31))
    stored(hass_storage, {"fetched_at": old_stamp, "schools": [OLD]})
    api.schools_list.return_value = make_schools("New")
    schools = await SchoolsCache(hass).async_get()
    assert names(schools) == ["New"]
    saved = hass_storage[SCHOOLS_CACHE_FILE]["data"]
    assert saved["fetched_at"] != old_stamp
    assert [school["name"] for school in saved["schools"]] == ["New"]


async def test_expired_cache_survives_failed_refresh(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    api: AsyncMock,
    caplog: pytest.LogCaptureFixture,
):
    """When the server fails the expired list is still returned and kept stored."""
    old_stamp = fetched(timedelta(days=40))
    stored(hass_storage, {"fetched_at": old_stamp, "schools": [OLD]})
    api.schools_list.return_value = None
    schools = await SchoolsCache(hass).async_get()
    assert names(schools) == ["Old school"]
    assert hass_storage[SCHOOLS_CACHE_FILE]["data"]["fetched_at"] == old_stamp
    assert "using the cached list" in caplog.text


async def test_no_cache_and_failed_fetch_raises(
    hass: HomeAssistant, hass_storage: dict[str, Any], api: AsyncMock
):
    """Without any cache a network failure surfaces to the caller."""
    api.schools_list.side_effect = ClientError("offline")
    with pytest.raises(SchoolsFetchError):
        await SchoolsCache(hass).async_get()
    assert SCHOOLS_CACHE_FILE not in hass_storage


async def test_fetch_timeout_raises(
    hass: HomeAssistant, hass_storage: dict[str, Any], api: AsyncMock
):
    """A fetch that hangs is cut off and reported as a fetch error."""

    async def hang(*_: Any) -> None:
        await asyncio.sleep(5)

    api.schools_list.side_effect = hang
    with (
        patch("custom_components.bakalari.schools_cache.SCHOOLS_FETCH_TIMEOUT", 0.01),
        pytest.raises(SchoolsFetchError),
    ):
        await SchoolsCache(hass).async_refresh()


async def test_force_refresh_ignores_fresh_cache(
    hass: HomeAssistant, hass_storage: dict[str, Any], api: AsyncMock
):
    """force_refresh fetches even when the cache is fresh."""
    stored(hass_storage, {"fetched_at": fetched(timedelta(hours=1)), "schools": [OLD]})
    api.schools_list.return_value = make_schools("New")
    schools = await SchoolsCache(hass).async_get(force_refresh=True)
    assert names(schools) == ["New"]
    api.schools_list.assert_awaited_once()


async def test_empty_server_response_is_a_failure(
    hass: HomeAssistant, hass_storage: dict[str, Any], api: AsyncMock
):
    """An empty list from the server never overwrites a usable cache."""
    stored(hass_storage, {"fetched_at": fetched(timedelta(days=60)), "schools": [OLD]})
    api.schools_list.return_value = Schools()
    schools = await SchoolsCache(hass).async_get()
    assert names(schools) == ["Old school"]
    assert hass_storage[SCHOOLS_CACHE_FILE]["data"]["schools"] == [OLD]


async def test_v1_list_is_migrated_and_treated_as_expired(
    hass: HomeAssistant, hass_storage: dict[str, Any], api: AsyncMock
):
    """The bare v1 list is wrapped, refreshed when possible and kept as fallback."""
    stored(hass_storage, [OLD], version=1)
    api.schools_list.return_value = None
    schools = await SchoolsCache(hass).async_get()
    assert names(schools) == ["Old school"]
    api.schools_list.assert_awaited_once()
    saved = hass_storage[SCHOOLS_CACHE_FILE]
    assert saved["version"] == 2
    assert saved["data"] == {"fetched_at": None, "schools": [OLD]}

    api.schools_list.return_value = make_schools("New")
    schools = await SchoolsCache(hass).async_get()
    assert names(schools) == ["New"]
    assert hass_storage[SCHOOLS_CACHE_FILE]["data"]["fetched_at"] is not None


async def test_incomplete_list_never_replaces_cache(
    hass: HomeAssistant, hass_storage: dict[str, Any], api: AsyncMock
):
    """A fetch with failed towns is a failure: the complete cache stays as it was."""
    old_stamp = fetched(timedelta(days=45))
    stored(hass_storage, {"fetched_at": old_stamp, "schools": [OLD]})
    partial = make_schools("Only one town answered")
    partial.failed_towns = ["Brno", "Praha"]
    api.schools_list.return_value = partial
    schools = await SchoolsCache(hass).async_get()
    assert names(schools) == ["Old school"]
    assert hass_storage[SCHOOLS_CACHE_FILE]["data"] == {
        "fetched_at": old_stamp,
        "schools": [OLD],
    }
    with pytest.raises(SchoolsFetchError):
        await SchoolsCache(hass).async_refresh()
