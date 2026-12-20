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
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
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
from .coordinator_events import BakalariEventsCoordinator
from .coordinator_final_marks import BakalariFinalMarksCoordinator
from .coordinator_homeworks import BakalariHomeworksCoordinator
from .coordinator_marks import BakalariMarksCoordinator
from .coordinator_measures import BakalariMeasuresCoordinator
from .coordinator_messages import BakalariMessagesCoordinator
from .coordinator_noticeboard import BakalariNoticeboardCoordinator
from .coordinator_payments import BakalariPaymentsCoordinator
from .coordinator_presence import BakalariPresenceCoordinator
from .coordinator_subjects import BakalariSubjectsCoordinator
from .coordinator_substitutions import BakalariSubstitutionsCoordinator
from .coordinator_timetable import BakalariTimetableCoordinator
from .coordinator_user import BakalariUserCoordinator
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


def _parse_predicted_marks(raw: Any) -> list[tuple[str, int]]:
    """Normalise the ``marks`` field of ``predict_average`` to (text, weight) pairs."""
    if not isinstance(raw, list) or not raw:
        msg = "Zadejte alespoň jednu známku v poli 'marks'."
        raise HomeAssistantError(msg)
    marks: list[tuple[str, int]] = []
    for item in raw:
        if isinstance(item, dict):
            text = str(item.get("mark") or item.get("mark_text") or "").strip()
            weight = item.get("weight", 1)
        else:
            text, _, weight = str(item).partition(":")
            text = text.strip()
            weight = weight or 1
        try:
            weight_int = int(weight)
        except (TypeError, ValueError) as err:
            msg = f"Neplatná váha známky: {weight!r}"
            raise HomeAssistantError(msg) from err
        if not text or weight_int < 1:
            msg = f"Neplatná známka: {item!r} (očekáváno např. {{'mark': '1', 'weight': 5}})"
            raise HomeAssistantError(msg)
        marks.append((text, weight_int))
    return marks


async def _srv_predict_average(
    hass: HomeAssistant, call: ServiceCall
) -> ServiceResponse:
    """Ask the school server what the subject average would be with extra marks."""
    coord: BakalariMarksCoordinator = _runtime_data(hass)["marks"]
    result = await coord.async_what_if(
        call.data.get("child_key"),
        str(call.data["subject_id"]),
        _parse_predicted_marks(call.data.get("marks")),
    )
    return cast_response(result)


def cast_response(result: dict[str, Any]) -> ServiceResponse:
    """Return a what-if result as a service response."""
    return dict(result)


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
        "refresh_substitutions": partial(_srv_refresh, hass, "substitutions"),
        "refresh_events": partial(_srv_refresh, hass, "events"),
        "refresh_subjects": partial(_srv_refresh, hass, "subjects"),
        "refresh_measures": partial(_srv_refresh, hass, "measures"),
        "refresh_final_marks": partial(_srv_refresh, hass, "final_marks"),
        "refresh_payments": partial(_srv_refresh_optional, hass, "payments"),
        "refresh_presence": partial(_srv_refresh_optional, hass, "presence"),
        "refresh_user": partial(_srv_refresh, hass, "user"),
        "sign_all_marks": partial(_srv_sign_marks, hass),
    }


# Services returning data (``SupportsResponse.ONLY``), registered separately.
_RESPONSE_SERVICES: dict[str, Callable[..., Any]] = {
    "predict_average": _srv_predict_average,
}


async def _srv_refresh_optional(
    hass: HomeAssistant, coordinator: str, _call: ServiceCall
) -> None:
    """Refresh a coordinator that exists only for some schools (presence, payments)."""
    coord = _runtime_data(hass).get(coordinator)
    if coord is None:
        msg = f"Modul '{coordinator}' není u žádného dítěte dostupný."
        raise HomeAssistantError(msg)
    await coord.async_refresh()


def _register_services(hass: HomeAssistant) -> None:
    """Register the integration services once per Home Assistant instance."""
    for name, handler in _service_handlers(hass).items():
        if not hass.services.has_service(DOMAIN, name):
            hass.services.async_register(DOMAIN, name, handler)
    for name, handler in _RESPONSE_SERVICES.items():
        if not hass.services.has_service(DOMAIN, name):
            hass.services.async_register(
                DOMAIN,
                name,
                partial(handler, hass),
                supports_response=SupportsResponse.ONLY,
            )


@callback
def _unregister_services(hass: HomeAssistant) -> None:
    """Remove the services once no entry is loaded any more."""
    if hass.data.get(DOMAIN):
        return
    for name in (*_service_handlers(hass), *_RESPONSE_SERVICES):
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

    # One ``bakalari/get_<module>`` command per snapshot coordinator added in 1.10.
    # Each answers ``{"<module>": <snapshot>}`` for the child (first child by default).
    for module, selector in _WS_SNAPSHOT_SELECTORS.items():
        _register_ws_snapshot_command(hass, module, selector)

    @websocket_api.websocket_command(  # type: ignore[attr-defined]
        {
            vol.Required("type"): f"{DOMAIN}/what_if",
            vol.Required("config_entry_id"): str,
            vol.Optional("child_key"): str,
            vol.Required("subject_id"): str,
            vol.Required("marks"): list,
        }
    )
    @websocket_api.async_response  # type: ignore[attr-defined]
    async def ws_what_if(hass_, connection, msg):  # noqa: ANN001
        ceid = msg["config_entry_id"]
        coord: BakalariMarksCoordinator = hass.data[DOMAIN][ceid]["marks"]
        try:
            result = await coord.async_what_if(
                msg.get("child_key"),
                str(msg["subject_id"]),
                _parse_predicted_marks(msg["marks"]),
            )
        except HomeAssistantError as err:
            connection.send_error(msg["id"], "what_if_failed", str(err))
            return
        connection.send_result(msg["id"], {"result": result})

    websocket_api.async_register_command(hass, ws_what_if)


# runtime key -> name of the coordinator method returning the child's snapshot
_WS_SNAPSHOT_SELECTORS: dict[str, str] = {
    "user": "select_user",
    "substitutions": "select_substitutions",
    "events": "select_events",
    "subjects": "select_subjects",
    "measures": "select_measures",
    "final_marks": "select_final_marks",
    "payments": "select_payments",
}


def _register_ws_snapshot_command(
    hass: HomeAssistant, module: str, selector: str
) -> None:
    """Register ``bakalari/get_<module>`` returning the cached snapshot of a child."""

    @websocket_api.websocket_command(  # type: ignore[attr-defined]
        {
            vol.Required("type"): f"{DOMAIN}/get_{module}",
            vol.Required("config_entry_id"): str,
            vol.Optional("child_key"): str,
        }
    )
    @websocket_api.async_response  # type: ignore[attr-defined]
    async def ws_get_snapshot(hass_, connection, msg):  # noqa: ANN001
        ceid = msg["config_entry_id"]
        coord = hass.data[DOMAIN][ceid].get(module)
        if coord is None:
            connection.send_error(
                msg["id"], "module_unavailable", f"Modul '{module}' není dostupný."
            )
            return
        data = getattr(coord, selector)(msg.get("child_key"))
        connection.send_result(msg["id"], {module: data})

    websocket_api.async_register_command(hass, ws_get_snapshot)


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

    # The user profile tells which modules each school enables; fetch it first
    # so the module coordinators below poll only what exists. A failure here
    # must not block setup: the modules then fall back to their defaults.
    coord_user = BakalariUserCoordinator(hass, entry, children, _clients)
    await coord_user.async_refresh()
    # The optional coordinators and the module entities are decided from the
    # profile below. When the profile arrives later (transient failure at
    # start) or the school changes its modules, a reload redoes that decision.
    eligibility = coord_user.eligibility_signature()

    @callback
    def _on_user_update() -> None:
        nonlocal eligibility
        current = coord_user.eligibility_signature()
        if current is None or current == eligibility:
            return
        _LOGGER.info(
            "[class=%s module=%s] Module eligibility changed for entry=%s, reloading",
            async_setup_entry.__qualname__,
            __name__,
            entry.entry_id,
        )
        eligibility = current
        hass.config_entries.async_schedule_reload(entry.entry_id)

    entry.async_on_unload(coord_user.async_add_listener(_on_user_update))

    coord_substitutions = BakalariSubstitutionsCoordinator(
        hass, entry, children, _clients, coord_user
    )
    coord_events = BakalariEventsCoordinator(
        hass, entry, children, _clients, coord_user
    )
    coord_subjects = BakalariSubjectsCoordinator(
        hass, entry, children, _clients, coord_user
    )
    coord_measures = BakalariMeasuresCoordinator(
        hass, entry, children, _clients, coord_user
    )
    coord_final_marks = BakalariFinalMarksCoordinator(
        hass, entry, children, _clients, coord_user
    )
    # Class fund and the access system exist only on some schools: the
    # coordinators are created only when at least one child's school has them.
    coord_payments = BakalariPaymentsCoordinator(
        hass, entry, children, _clients, coord_user
    )
    coord_presence = BakalariPresenceCoordinator(
        hass, entry, children, _clients, coord_user
    )

    hass.data.setdefault(DOMAIN, {})
    runtime: dict[str, Any] = {
        "children": children,
        "clients": _clients,
        "marks": coord_marks,
        "messages": coord_msgs,
        "timetable": coord_tt,
        "noticeboard": coord_noticeboard,
        "absence": coord_absence,
        "homeworks": coord_homeworks,
        "user": coord_user,
        "substitutions": coord_substitutions,
        "events": coord_events,
        "subjects": coord_subjects,
        "measures": coord_measures,
        "final_marks": coord_final_marks,
    }
    optional_refreshes = []
    if coord_payments.enabled_children():
        runtime["payments"] = coord_payments
        optional_refreshes.append(coord_payments.async_refresh())
    if coord_presence.enabled_children():
        runtime["presence"] = coord_presence
        optional_refreshes.append(coord_presence.async_refresh())
    hass.data[DOMAIN][entry.entry_id] = runtime

    # Do the first refresh in parallel
    await asyncio.gather(
        coord_marks.async_config_entry_first_refresh(),
        coord_msgs.async_config_entry_first_refresh(),
        coord_tt.async_config_entry_first_refresh(),
        coord_noticeboard.async_config_entry_first_refresh(),
        coord_absence.async_config_entry_first_refresh(),
        # A failed fetch of the modules below must not block setup of the
        # other platforms
        coord_homeworks.async_refresh(),
        coord_substitutions.async_refresh(),
        coord_events.async_refresh(),
        coord_subjects.async_refresh(),
        coord_measures.async_refresh(),
        coord_final_marks.async_refresh(),
        *optional_refreshes,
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
