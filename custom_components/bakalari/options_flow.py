"""Options flow for Bakalari."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from async_bakalari_api import Bakalari, Credentials, Ex, Schools
from homeassistant import config_entries
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import voluptuous as vol

from .const import (
    CONF_ACCESS_TOKEN,
    CONF_CHILDREN,
    CONF_CREDENTIALS,
    CONF_HOMEWORKS_DAYS_BACK,
    CONF_NAME,
    CONF_REFRESH_TOKEN,
    CONF_SCHOOL,
    CONF_SERVER,
    CONF_SURNAME,
    CONF_USERNAME,
    HOMEWORKS_DEFAULT_DAYS_BACK,
    HOMEWORKS_MAX_DAYS_BACK,
    LOGIN_TIMEOUT,
    ChildRecord,
)
from .schools_cache import SchoolsCache, SchoolsFetchError
from .utils import child_from_raw, ensure_children_dict

_LOGGER = logging.getLogger(__name__)

# Texts shown through description_placeholders; the frontend does not
# translate placeholder values, so they are Czech like the menu labels.
NOTICE_SCHOOLS_REFRESHED = "Seznam škol byl obnoven ze serveru ({count} škol)."
NOTICE_SCHOOLS_REFRESH_FAILED = (
    "Seznam škol se nepodařilo obnovit, používá se uložený seznam."
)
NOTICE_SCHOOLS_UNAVAILABLE = (
    "Seznam škol není k dispozici: server neodpovídá a není uložená žádná kopie. "
    "Přidání dítěte nebo změna školy zatím nejsou možné."
)

# A task that finishes within this many seconds shows no progress indicator at
# all; a cache hit takes milliseconds and the menu can appear straight away.
PROGRESS_GRACE = 1.0
# Once shown, the indicator stays at least this long. The frontend subscribes
# to progress updates only after it has rendered the indicator, so a task that
# finished sooner would never get the dialog redrawn.
PROGRESS_MIN_VISIBLE = 1.0


class BakalariOptionsFlow(config_entries.OptionsFlowWithReload):
    """Options flow for Bakalari.

    We should enable add/modify/delete children in this flow.
    """

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        """Initialize BakalariOptionsFlow."""

        self.children = ensure_children_dict(
            config_entry.options.get(CONF_CHILDREN, {})
        )  # list(config_entry.options.get("children", []))
        self._edit_index = None
        self._schools: Schools | None = None
        self._schools_task: asyncio.Task[Schools] | None = None
        self._progress_shown_at: float | None = None
        self._schools_notice: str = ""
        self._new_child: dict[str, Any] | None = None
        self._edit_school_for: str | None = None

    async def async_step_init(self, user_input: dict[str, Any] | None = None):
        """Show the menu once the school list is available."""

        if self._schools is None:
            return await self.async_step_load_schools()

        actions = {
            "add": "Přidat nové dítě",
            "edit": "Upravit dítě",
            "delete": "Smazat dítě",
            "homeworks": "Nastavení domácích úkolů",
            "refresh_schools": "Obnovit seznam škol ze serveru",
        }

        data_schema = vol.Schema({vol.Required("action"): vol.In(actions)})
        if user_input is not None:
            steps = {
                "add": self.async_step_add_child,
                "edit": self.async_step_select_child_to_edit,
                "delete": self.async_step_select_child_to_delete,
                "homeworks": self.async_step_homeworks,
                "refresh_schools": self.async_step_refresh_schools,
            }
            return await steps[user_input["action"]]()

        notice, self._schools_notice = self._schools_notice, ""
        return self.async_show_form(
            step_id="init",
            data_schema=data_schema,
            description_placeholders={"notice": notice},
        )

    async def async_step_homeworks(self, user_input=None):
        """Configure how far back to fetch homework for this entry."""
        options = self.config_entry.options
        if user_input is not None:
            return self.async_create_entry(
                title="",
                data={
                    **options,
                    CONF_HOMEWORKS_DAYS_BACK: user_input[CONF_HOMEWORKS_DAYS_BACK],
                },
            )

        return self.async_show_form(
            step_id="homeworks",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_HOMEWORKS_DAYS_BACK,
                        default=options.get(
                            CONF_HOMEWORKS_DAYS_BACK, HOMEWORKS_DEFAULT_DAYS_BACK
                        ),
                    ): vol.All(int, vol.Range(min=0, max=HOMEWORKS_MAX_DAYS_BACK)),
                }
            ),
        )

    async def async_step_load_schools(self, user_input=None):
        """Load the school list behind a progress indicator, then go to the menu.

        The list is needed for adding a child or changing a school. Loading it
        may hit the network when the cache is missing or expired, so it runs as
        a task while the frontend shows progress.

        This is a step of its own, not part of ``init``: the flow manager only
        tells the frontend that a progress step finished when the step id
        changes, so a progress step named like the menu would leave the dialog
        spinning forever.
        """

        if self._schools_task is None:
            self._schools_task = await self._async_start_schools_task(
                SchoolsCache(self.hass).async_get()
            )
        if not self._schools_task.done():
            return self._async_show_schools_progress("load_schools", "loading_schools")
        try:
            self._schools = self._schools_task.result()
        except SchoolsFetchError:
            # No cache and no connection. Editing and deleting still work,
            # adding a child needs the list, so tell the user.
            self._schools = Schools()
            self._schools_notice = NOTICE_SCHOOLS_UNAVAILABLE
        self._schools_task = None
        return await self._async_finish_schools_progress()

    async def _async_start_schools_task(self, coro) -> asyncio.Task[Schools]:
        """Start loading schools and give a fast result a chance to finish."""
        task = self.hass.async_create_task(coro)
        self._progress_shown_at = None
        await asyncio.wait({task}, timeout=PROGRESS_GRACE)
        return task

    def _async_show_schools_progress(self, step_id: str, progress_action: str):
        """Show the progress indicator for the running schools task."""
        if self._progress_shown_at is None:
            self._progress_shown_at = time.monotonic()
        return self.async_show_progress(
            step_id=step_id,
            progress_action=progress_action,
            progress_task=self._schools_task,
        )

    async def _async_finish_schools_progress(self):
        """Continue to the menu once the schools task has been consumed.

        Without an indicator on screen the menu is returned directly: a
        ``progress_done`` result from the very first step would reach the
        frontend as is, because only ``async_configure`` resolves it. With an
        indicator on screen the step must end with ``progress_done``, held
        back until the indicator was visible long enough.
        """
        if self._progress_shown_at is None:
            return await self.async_step_init()
        remaining = PROGRESS_MIN_VISIBLE - (time.monotonic() - self._progress_shown_at)
        self._progress_shown_at = None
        if remaining > 0:
            await asyncio.sleep(remaining)
        return self.async_show_progress_done(next_step_id="init")

    async def async_step_refresh_schools(self, user_input=None):
        """Refresh the school list from the server on demand, then return to the menu."""

        if self._schools_task is None:
            self._schools_task = await self._async_start_schools_task(
                SchoolsCache(self.hass).async_refresh()
            )
        if not self._schools_task.done():
            return self._async_show_schools_progress(
                "refresh_schools", "refreshing_schools"
            )
        try:
            self._schools = self._schools_task.result()
            self._schools_notice = NOTICE_SCHOOLS_REFRESHED.format(
                count=len(self._schools.school_list)
            )
        except SchoolsFetchError:
            # Keep whatever list we had, the user just needs to know which case
            # this is: a stale copy in use, or no list at all.
            self._schools_notice = (
                NOTICE_SCHOOLS_REFRESH_FAILED
                if self._schools is not None and self._schools.school_list
                else NOTICE_SCHOOLS_UNAVAILABLE
            )
        self._schools_task = None
        return await self._async_finish_schools_progress()

    async def async_step_select_child_to_edit(self, user_input=None):
        """Step to select child for editing."""

        options = {
            cid: f"{child.get(CONF_NAME, '')} {child.get(CONF_SURNAME, '')}".strip()
            for cid, child in self.children.items()
        }

        data_schema = vol.Schema({vol.Required("action"): vol.In(options)})

        if user_input is not None:
            action = user_input["action"]
            self._edit_index = action
            return await self.async_step_edit_child()

        return self.async_show_form(
            step_id="select_child_to_edit", data_schema=data_schema
        )

    async def async_step_add_child(self, user_input=None):
        """Step add child."""

        data_schema = vol.Schema(
            {
                vol.Required("name"): str,
                vol.Required("surname"): str,
            }
        )

        if user_input is not None:
            self._new_child = {
                "name": user_input["name"],
                "surname": user_input["surname"],
            }

            return await self.async_step_select_city()

        return self.async_show_form(step_id="add_child", data_schema=data_schema)

    async def async_step_select_city(self, user_input=None):
        """Step select city."""

        data_schema = vol.Schema(
            {vol.Required("city"): vol.In(self._schools.get_all_towns())}
        )

        # we have city selected
        if user_input is not None:
            self._selected_city = user_input["city"]
            return await self.async_step_select_school()

        # we have to select city
        return self.async_show_form(step_id="select_city", data_schema=data_schema)

    async def async_step_select_school(self, user_input=None):
        """Step select school."""

        _schools = [
            school.name
            for school in self._schools.get_schools_by_town(self._selected_city)
        ]

        data_schema = vol.Schema({vol.Required(CONF_SCHOOL): vol.In(_schools)})

        if user_input is not None:
            url = self._schools.get_url(name=user_input[CONF_SCHOOL])
            server = url if isinstance(url, str) and url else ""
            if self._edit_school_for:
                # A new school means a new server, so the stored tokens are
                # worthless. The login step collects fresh ones before anything
                # is saved; until then the entry stays untouched.
                child = self.children[self._edit_school_for]
                child[CONF_SCHOOL] = user_input[CONF_SCHOOL]
                child[CONF_SERVER] = server
            else:
                self._new_child[CONF_SCHOOL] = user_input[CONF_SCHOOL]  # pyright: ignore[reportOptionalSubscript]
                self._new_child[CONF_SERVER] = server  # pyright: ignore[reportOptionalSubscript]
            return await self.async_step_login()

        return self.async_show_form(step_id="select_school", data_schema=data_schema)

    async def async_step_login(self, user_input=None):
        """Log in to the school's server and store the tokens.

        Shared by adding a child and by changing the school of an existing one:
        in both cases the child needs tokens for the server it now points to.
        """

        editing = self._edit_school_for
        record: dict[str, Any] = (
            self.children[editing] if editing else self._new_child  # pyright: ignore[reportAssignmentType]
        ) or {}
        school = str(record.get(CONF_SCHOOL) or "")
        server = str(record.get(CONF_SERVER) or "")
        if not server and self._schools is not None:
            url = self._schools.get_url(name=school)
            server = url if isinstance(url, str) else ""

        data_schema = vol.Schema(
            {
                vol.Required(CONF_USERNAME, default=record.get(CONF_USERNAME, "")): str,
                vol.Required("password"): str,
            }
        )
        placeholders = {"school": school}

        if user_input is None:
            return self.async_show_form(
                step_id="login",
                data_schema=data_schema,
                description_placeholders=placeholders,
            )

        try:
            session = async_get_clientsession(self.hass)
            async with (
                asyncio.timeout(LOGIN_TIMEOUT),
                Bakalari(server, session=session) as api,
            ):
                credentials: Credentials = await api.first_login(
                    user_input[CONF_USERNAME], user_input["password"]
                )
        except Ex.InvalidLogin:
            return self.async_show_form(
                step_id="login",
                data_schema=data_schema,
                errors={"base": "invalid_login"},
                description_placeholders=placeholders,
            )
        except Exception:  # noqa: BLE001 - anything else is a connection problem to the user
            _LOGGER.exception("Login to %s failed", server)
            return self.async_show_form(
                step_id="login",
                data_schema=data_schema,
                errors={"base": "cannot_connect"},
                description_placeholders=placeholders,
            )

        tokens = {
            CONF_ACCESS_TOKEN: credentials.access_token or "",
            CONF_REFRESH_TOKEN: credentials.refresh_token or "",
        }
        if editing:
            child_id = editing
            record[CONF_USERNAME] = user_input[CONF_USERNAME]
            self._edit_school_for = None
        else:
            self._new_child["credentials"] = credentials  # pyright: ignore[reportOptionalSubscript]
            self._new_child[CONF_USERNAME] = user_input[CONF_USERNAME]  # pyright: ignore[reportOptionalSubscript]
            self._new_child[CONF_SERVER] = server  # pyright: ignore[reportOptionalSubscript]
            child_id, child = child_from_raw(self._new_child)
            child.pop(CONF_ACCESS_TOKEN, None)
            child.pop(CONF_REFRESH_TOKEN, None)
            self.children[child_id] = child

        entry = self.config_entry
        self.hass.config_entries.async_update_entry(
            entry,
            data={
                **entry.data,
                CONF_CREDENTIALS: {
                    **entry.data.get(CONF_CREDENTIALS, {}),
                    child_id: tokens,
                },
            },
        )

        # Logging in again can replace tokens without changing child options.
        if entry.options.get(CONF_CHILDREN, {}) == self.children:
            self.hass.config_entries.async_schedule_reload(entry.entry_id)
        return self.async_create_entry(
            title="",
            data={**entry.options, CONF_CHILDREN: self.children},
        )

    async def async_step_edit_child(self, user_input=None):
        """Step to edit an existing child."""

        child_id = self._edit_index
        child: ChildRecord = self.children.get(child_id)  # type: ignore[assignment]
        if not child:
            # fallback, child not found
            return self.async_step_init()

        school: str = child.get(CONF_SCHOOL)
        school_label: str = f"Změnit školu (aktuálně: {school})"

        data_schema = vol.Schema(
            {
                vol.Required(CONF_NAME, default=child.get(CONF_NAME, "")): str,
                vol.Required(CONF_SURNAME, default=child.get(CONF_SURNAME, "")): str,
                vol.Required(CONF_USERNAME, default=child.get(CONF_USERNAME, "")): str,
                vol.Optional(
                    school_label, description=child.get(CONF_SCHOOL, "")
                ): bool,
            }
        )

        if user_input is not None:
            # Update values
            child[CONF_NAME] = user_input[CONF_NAME]
            child[CONF_SURNAME] = user_input[CONF_SURNAME]
            child[CONF_SCHOOL] = (
                child.get(CONF_SCHOOL) if not user_input.get(school_label) else ""
            )
            child[CONF_USERNAME] = user_input[CONF_USERNAME]

            self.children[child_id] = child  # type: ignore[assignment]

            if not user_input.get(school_label, False):
                return self.async_create_entry(
                    title="",
                    data={**self.config_entry.options, CONF_CHILDREN: self.children},
                )

            self._edit_school_for = child_id
            return await self.async_step_select_city()

        return self.async_show_form(step_id="edit_child", data_schema=data_schema)

    async def async_step_select_child_to_delete(self, user_input=None):
        """Delete a child."""

        options = {
            cid: f"{child.get(CONF_NAME, '')} {child.get(CONF_SURNAME, '')}".strip()
            for cid, child in self.children.items()
        }

        data_schema = vol.Schema({vol.Required("child_id"): vol.In(options)})

        if user_input is not None:
            child_id = user_input["child_id"]
            self.children.pop(child_id)
            entry = self.config_entry
            credentials = dict(entry.data.get(CONF_CREDENTIALS, {}))
            credentials.pop(child_id, None)
            options = {**entry.options, CONF_CHILDREN: self.children}
            # Remove the child and its tokens in one write. The flow manager
            # then finds the options unchanged, so schedule the reload here.
            self.hass.config_entries.async_update_entry(
                entry,
                data={**entry.data, CONF_CREDENTIALS: credentials},
                options=options,
            )
            self.hass.config_entries.async_schedule_reload(entry.entry_id)
            return self.async_create_entry(title="", data=options)

        return self.async_show_form(
            step_id="select_child_to_delete", data_schema=data_schema
        )
