"""Custom component for Bakalari API."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Coroutine
from functools import partial
import logging
from typing import Any

from async_bakalari_api import configure_logging
from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import issue_registry as ir
import voluptuous as vol

from .api import BakalariClient
from .children import ChildrenIndex
from .const import (
    CONF_ACCESS_TOKEN,
    CONF_CHILDREN,
    CONF_CREDENTIALS,
    CONF_REFRESH_TOKEN,
    DOMAIN,
    ISSUE_MULTIPLE_CONFIG_ENTRIES,
    MANUFACTURER,
    MODEL,
    PLATFORMS,
    SW_VERSION,
)
from .coordinator_absence import BakalariAbsenceCoordinator
from .coordinator_homeworks import BakalariHomeworksCoordinator
from .coordinator_marks import BakalariMarksCoordinator
from .coordinator_messages import BakalariMessagesCoordinator
from .coordinator_noticeboard import BakalariNoticeboardCoordinator
from .coordinator_timetable import BakalariTimetableCoordinator
from .utils import device_ident, ensure_children_dict

_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


class CustomFormatter(logging.Formatter):
    """Custom formater for module."""

    black = "\u001b[30m"
    yellow = "\u001b[33m"
    red = "\u001b[31m"
    bold_red = "\x1b[31;1m"
    reset = "\u001b[0m"
    green = "\u001b[32m"
    grey = "\u001b[30m"
    blue = "\u001b[34m"
    magenta = "\u001b[35m"
    cyan = "\u001b[36m"
    white = "\u001b[37m"

    _format = f"%(asctime)s - %(levelname)s [%(name)s] %(funcName)s{reset}\nMessage: %(message)s)"
    dateformat = "%d/%m/%Y %H:%M:%S"

    FORMATS = {
        logging.DEBUG: blue + _format + reset,
        logging.INFO: green + _format + reset,
        logging.WARNING: yellow + _format + reset,
        logging.ERROR: bold_red + _format + reset,
        logging.CRITICAL: bold_red + _format + reset,
    }

    def format(self, record):
        """Format string."""

        log_fmt = self.FORMATS.get(record.levelno)
        formatter = logging.Formatter(log_fmt, datefmt=self.dateformat)
        return formatter.format(record)


async def async_setup(hass: HomeAssistant, config) -> bool:
    """Set up the Bakalari component."""

    _dev_console_handler_for(
        logging.getLogger("custom_components.bakalari"), CustomFormatter()
    )
    hass.data.setdefault(DOMAIN, {})
    return True


def _dev_console_handler_for(
    logger: logging.Logger, formatter: logging.Formatter | None
) -> None:
    """Přidej konzolový handler jen když žádný není – vhodné pro lokální skripty, NE pro HA."""
    # pokud už nějaké handlery existují (na loggeru NEBO u předků), nedělej nic
    # if logger.hasHandlers():
    #     return
    existing = [h for h in logger.handlers if getattr(h, "_bakalari_dev", False)]
    if existing:
        if formatter is not None:
            existing[0].setFormatter(formatter)
        logger.propagate = False
        configure_logging(logger.getEffectiveLevel())
        return

    h = logging.StreamHandler()  # default: stderr
    if formatter is None:
        formatter = logging.Formatter("[%(levelname)s] %(name)s: %(message)s")
    h.setFormatter(formatter)
    h._bakalari_dev = True  # pyright: ignore[reportAttributeAccessIssue]

    # level nech na loggeru; handler level nenech NOTSET explicitně – zbytečné
    logger.addHandler(h)
    # Zachovej propagaci, ať se to dá přesměrovat nadřazeným loggerem, pokud se objeví.
    logger.propagate = False
    configure_logging(logger.getEffectiveLevel())


def _register_devices(
    hass: HomeAssistant, entry: ConfigEntry, children: ChildrenIndex
) -> None:
    """Register one device per child in the device registry."""
    devreg = dr.async_get(hass)
    for child in children.children:
        devreg.async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={device_ident(entry.entry_id, child.key)},
            manufacturer=MANUFACTURER,
            name=f"Bakaláři – {child.display_name}",
            model=MODEL,
            sw_version=SW_VERSION,
        )


def _runtime_data(hass: HomeAssistant) -> dict[str, Any]:
    """Return the runtime data (coordinators, clients) the services act on.

    The services are domain-wide, so they are resolved at call time against
    the first configured entry that is loaded. With a single entry, which is
    all the manifest allows, that is simply the entry.
    """
    loaded: dict[str, dict[str, Any]] = hass.data.get(DOMAIN, {})
    for entry in hass.config_entries.async_entries(
        DOMAIN, include_ignore=False, include_disabled=False
    ):
        if entry.entry_id in loaded:
            return loaded[entry.entry_id]
    msg = "Integrace Bakaláři není načtena."
    raise HomeAssistantError(msg)


async def _srv_mark_seen(hass: HomeAssistant, call: ServiceCall) -> None:
    coord = _runtime_data(hass)["marks"]
    await coord.async_mark_seen(call.data["mark_id"], call.data.get("child_key"))
    await coord.async_request_refresh()


async def _srv_mark_message_seen(hass: HomeAssistant, call: ServiceCall) -> None:
    coord = _runtime_data(hass)["messages"]
    await coord.async_mark_message_seen(
        call.data["message_id"], call.data.get("child_key")
    )
    await coord.async_refresh()


async def _srv_refresh(
    hass: HomeAssistant, coordinator: str, _call: ServiceCall
) -> None:
    await _runtime_data(hass)[coordinator].async_refresh()


async def _srv_sign_marks(hass: HomeAssistant, call: ServiceCall) -> None:
    child_key = call.data["child_key"]
    coord: BakalariMarksCoordinator = _runtime_data(hass)["marks"]
    try:
        await coord.async_sign_marks(child_key, call.data["subjects"])
    except Exception as err:
        msg = f"Nepodařilo se podepsat známky pro {child_key}: {err}"
        raise HomeAssistantError(msg) from err
    else:
        await coord.async_refresh()


def _service_handlers(
    hass: HomeAssistant,
) -> dict[str, Callable[[ServiceCall], Coroutine[Any, Any, None]]]:
    """Map service names to handlers bound to this Home Assistant instance."""
    return {
        "mark_as_seen": partial(_srv_mark_seen, hass),
        "refresh": partial(_srv_refresh, hass, "marks"),
        "mark_message_as_seen": partial(_srv_mark_message_seen, hass),
        "refresh_messages": partial(_srv_refresh, hass, "messages"),
        "refresh_timetable": partial(_srv_refresh, hass, "timetable"),
        "refresh_absence": partial(_srv_refresh, hass, "absence"),
        "refresh_homeworks": partial(_srv_refresh, hass, "homeworks"),
        "sign_all_marks": partial(_srv_sign_marks, hass),
    }


def _register_services(hass: HomeAssistant) -> None:
    """Register the integration services once per Home Assistant instance."""
    for name, handler in _service_handlers(hass).items():
        if not hass.services.has_service(DOMAIN, name):
            hass.services.async_register(DOMAIN, name, handler)


@callback
def _unregister_services(hass: HomeAssistant) -> None:
    """Remove the services once no entry is loaded any more."""
    if hass.data.get(DOMAIN):
        return
    for name in _service_handlers(hass):
        hass.services.async_remove(DOMAIN, name)


def _register_websocket(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Register WebSocket API commands."""

    @websocket_api.websocket_command(  # type: ignore[attr-defined]
        {
            vol.Required("type"): f"{DOMAIN}/get_marks",
            vol.Required("config_entry_id"): str,
            vol.Optional("child_key"): str,
            vol.Optional("limit", default=50): int,
        }
    )
    @websocket_api.async_response  # type: ignore[attr-defined]
    async def ws_get_marks(hass_, connection, msg):  # noqa: ANN001
        ceid = msg["config_entry_id"]
        limit = msg.get("limit", 50)
        child_key = msg.get("child_key")
        data = hass.data[DOMAIN][ceid]["marks"].select_marks(child_key, limit)
        connection.send_result(msg["id"], {"items": data})

    websocket_api.async_register_command(hass, ws_get_marks)

    @websocket_api.websocket_command(  # type: ignore[attr-defined]
        {
            vol.Required("type"): f"{DOMAIN}/get_messages",
            vol.Required("config_entry_id"): str,
            vol.Optional("child_key"): str,
            vol.Optional("limit", default=50): int,
        }
    )
    @websocket_api.async_response  # type: ignore[attr-defined]
    async def ws_get_messages(hass_, connection, msg):  # noqa: ANN001
        ceid = msg["config_entry_id"]
        limit = msg.get("limit", 50)
        child_key = msg.get("child_key")
        data = hass.data[DOMAIN][ceid]["messages"].select_messages(child_key, limit)
        connection.send_result(msg["id"], {"items": data})

    websocket_api.async_register_command(hass, ws_get_messages)

    @websocket_api.websocket_command(  # type: ignore[attr-defined]
        {
            vol.Required("type"): f"{DOMAIN}/get_timetable",
            vol.Required("config_entry_id"): str,
            vol.Optional("child_key"): str,
            vol.Optional("limit", default=3): int,
        }
    )
    @websocket_api.async_response  # type: ignore[attr-defined]
    async def ws_get_timetable(hass_, connection, msg):  # noqa: ANN001
        ceid = msg["config_entry_id"]
        limit = msg.get("limit", 3)
        child_key = msg.get("child_key")
        data = hass.data[DOMAIN][ceid]["timetable"].select_timetable(child_key, limit)
        connection.send_result(msg["id"], {"items": data})

    websocket_api.async_register_command(hass, ws_get_timetable)

    @websocket_api.websocket_command(  # type: ignore[attr-defined]
        {
            vol.Required("type"): f"{DOMAIN}/get_absence",
            vol.Required("config_entry_id"): str,
            vol.Optional("child_key"): str,
        }
    )
    @websocket_api.async_response  # type: ignore[attr-defined]
    async def ws_get_absence(hass_, connection, msg):  # noqa: ANN001
        ceid = msg["config_entry_id"]
        child_key = msg.get("child_key")
        data = hass.data[DOMAIN][ceid]["absence"].select_absence(child_key)
        connection.send_result(msg["id"], {"absence": data})

    websocket_api.async_register_command(hass, ws_get_absence)


@callback
def _async_update_multiple_entries_issue(hass: HomeAssistant) -> None:
    """Raise a repair issue while more than one config entry exists.

    The integration is one hub holding every child and school, so a second
    entry is a misconfiguration: the ``bakalari.*`` services are domain-wide
    and act on one entry only.
    """
    entries = hass.config_entries.async_entries(
        DOMAIN, include_ignore=False, include_disabled=False
    )
    if len(entries) > 1:
        ir.async_create_issue(
            hass,
            DOMAIN,
            ISSUE_MULTIPLE_CONFIG_ENTRIES,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_MULTIPLE_CONFIG_ENTRIES,
            translation_placeholders={"count": str(len(entries))},
            learn_more_url="https://github.com/schizza/bakalari-ha#jedna-polo%C5%BEka-integrace",
        )
    else:
        ir.async_delete_issue(hass, DOMAIN, ISSUE_MULTIPLE_CONFIG_ENTRIES)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up of Bakalari component."""

    _async_update_multiple_entries_issue(hass)

    children: ChildrenIndex = ChildrenIndex.from_entry(entry)

    # create shared library for each child
    _clients: dict[str, BakalariClient] = {}
    for child in children.children:
        _LOGGER.debug(
            "[class=%s module=%s] Creating client for child: %s",
            object.__name__,
            __name__,
            child.display_name,
        )

        _client = BakalariClient(
            hass, entry, children.option_key_for_child(child.key) or ""
        )
        _clients[child.key] = _client

    coord_marks = BakalariMarksCoordinator(hass, entry, children, _clients)
    coord_msgs = BakalariMessagesCoordinator(hass, entry, children, _clients)
    coord_tt = BakalariTimetableCoordinator(hass, entry, children, _clients)
    coord_noticeboard: BakalariNoticeboardCoordinator = BakalariNoticeboardCoordinator(
        hass, entry, children, _clients
    )
    coord_absence = BakalariAbsenceCoordinator(hass, entry, children, _clients)
    coord_homeworks = BakalariHomeworksCoordinator(hass, entry, children, _clients)

    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = {
        "children": children,
        "clients": _clients,
        "marks": coord_marks,
        "messages": coord_msgs,
        "timetable": coord_tt,
        "noticeboard": coord_noticeboard,
        "absence": coord_absence,
        "homeworks": coord_homeworks,
    }

    # Do the first refresh in parallel
    await asyncio.gather(
        coord_marks.async_config_entry_first_refresh(),
        coord_msgs.async_config_entry_first_refresh(),
        coord_tt.async_config_entry_first_refresh(),
        coord_noticeboard.async_config_entry_first_refresh(),
        coord_absence.async_config_entry_first_refresh(),
        # A failed homeworks fetch must not block setup of the other platforms
        coord_homeworks.async_refresh(),
    )

    # Device Registry
    _register_devices(hass, entry, children)

    # Services and WebSocket API
    _register_services(hass)
    _register_websocket(hass, entry)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Move tokens out of options while retaining child configuration."""
    if entry.version > 2:
        return False
    if entry.version == 1:
        children = ensure_children_dict(entry.options.get(CONF_CHILDREN, {}))
        credentials = {}
        for child_id, child in children.items():
            credentials[child_id] = {
                CONF_ACCESS_TOKEN: child.pop(CONF_ACCESS_TOKEN, ""),
                CONF_REFRESH_TOKEN: child.pop(CONF_REFRESH_TOKEN, ""),
            }
        hass.config_entries.async_update_entry(
            entry,
            data={**entry.data, CONF_CREDENTIALS: credentials},
            options={**entry.options, CONF_CHILDREN: children},
            version=2,
        )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""

    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        hass.data[DOMAIN].pop(entry.entry_id, None)
        _unregister_services(hass)
    _async_update_multiple_entries_issue(hass)
    return ok


async def async_remove_entry(hass: HomeAssistant, _entry: ConfigEntry) -> None:
    """Re-evaluate the repair issue once an entry is gone."""
    _async_update_multiple_entries_issue(hass)
