"""Options flow for Bakalari."""

from __future__ import annotations

import asyncio
from typing import Any

from async_bakalari_api import Bakalari, Credentials, Ex, Schools
from homeassistant import config_entries
import voluptuous as vol

from .const import (
    CONF_ACCESS_TOKEN,
    CONF_CHILDREN,
    CONF_CREDENTIALS,
    CONF_NAME,
    CONF_REFRESH_TOKEN,
    CONF_SCHOOL,
    CONF_SERVER,
    CONF_SURNAME,
    CONF_USERNAME,
    ChildRecord,
)
from .schools_cache import SchoolsCache, SchoolsFetchError
from .utils import child_from_raw, ensure_children_dict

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
        self._schools_notice: str = ""
        self._new_child: dict[str, Any] | None = None
        self._edit_school_for: str | None = None

    async def async_step_init(self, user_input: dict[str, Any] | None = None):
        """Load the school list behind a progress indicator, then show the menu.

        The list is needed for adding a child or changing a school. Loading it
        may hit the network when the cache is missing or expired, so it runs as
        a task while the frontend shows progress.
        """

        if self._schools is None:
            if self._schools_task is None:
                self._schools_task = self.hass.async_create_task(
                    SchoolsCache(self.hass).async_get()
                )
            if not self._schools_task.done():
                return self.async_show_progress(
                    step_id="init",
                    progress_action="loading_schools",
                    progress_task=self._schools_task,
                )
            try:
                self._schools = self._schools_task.result()
            except SchoolsFetchError:
                # No cache and no connection. Editing and deleting still work,
                # adding a child needs the list, so tell the user.
                self._schools = Schools()
                self._schools_notice = NOTICE_SCHOOLS_UNAVAILABLE
            self._schools_task = None
            return self.async_show_progress_done(next_step_id="init")

        actions = {
            "add": "Přidat nové dítě",
            "edit": "Upravit dítě",
            "delete": "Smazat dítě",
            "refresh_schools": "Obnovit seznam škol ze serveru",
        }

        data_schema = vol.Schema({vol.Required("action"): vol.In(actions)})
        if user_input is not None:
            action = user_input["action"]
            if action == "add":
                return await self.async_step_add_child()
            if action == "edit":
                return await self.async_step_select_child_to_edit()
            if action == "delete":
                return await self.async_step_select_child_to_delete()
            if action == "refresh_schools":
                return await self.async_step_refresh_schools()

        notice, self._schools_notice = self._schools_notice, ""
        return self.async_show_form(
            step_id="init",
            data_schema=data_schema,
            description_placeholders={"notice": notice},
        )

    async def async_step_refresh_schools(self, user_input=None):
        """Refresh the school list from the server on demand, then return to the menu."""

        if self._schools_task is None:
            self._schools_task = self.hass.async_create_task(
                SchoolsCache(self.hass).async_refresh()
            )
        if not self._schools_task.done():
            return self.async_show_progress(
                step_id="refresh_schools",
                progress_action="refreshing_schools",
                progress_task=self._schools_task,
            )
        try:
            self._schools = self._schools_task.result()
            self._schools_notice = NOTICE_SCHOOLS_REFRESHED.format(
                count=len(self._schools.school_list)
            )
        except SchoolsFetchError:
            # Keep whatever list we had, the user just needs to know.
            self._schools_notice = NOTICE_SCHOOLS_REFRESH_FAILED
        self._schools_task = None
        return self.async_show_progress_done(next_step_id="init")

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
            # change school for child — update URL, clear tokens, re-auth
            if self._edit_school_for:
                child = self.children[self._edit_school_for]
                child[CONF_SCHOOL] = user_input[CONF_SCHOOL]
                url = self._schools.get_url(name=user_input[CONF_SCHOOL])
                child[CONF_SERVER] = (
                    url if isinstance(url, str) and url else ""
                )
                child[CONF_ACCESS_TOKEN] = ""
                child[CONF_REFRESH_TOKEN] = ""
                self.children[self._edit_school_for] = child

                self._new_child = {
                    CONF_SCHOOL: child[CONF_SCHOOL],
                    CONF_SERVER: child[CONF_SERVER],
                    CONF_NAME: child.get(CONF_NAME, ""),
                    CONF_SURNAME: child.get(CONF_SURNAME, ""),
                    CONF_USERNAME: child.get(CONF_USERNAME, ""),
                }
                return await self.async_step_reauth_school()

            self._new_child[CONF_SCHOOL] = user_input[CONF_SCHOOL]  # pyright: ignore[reportOptionalSubscript]
            self._new_child[CONF_SERVER] = self._schools.get_url(
                name=user_input[CONF_SCHOOL]
            )  # pyright: ignore[reportOptionalSubscript]
            return await self.async_step_login()

        return self.async_show_form(step_id="select_school", data_schema=data_schema)

    async def async_step_login(self, user_input=None):
        """Step login."""

        credentials: Credentials | None = None

        data_schema = vol.Schema(
            {
                vol.Required("username"): str,
                vol.Required("password"): str,
            }
        )

        # we have login data
        if user_input is not None:
            school_url = self._schools.get_url(self._new_child[CONF_SCHOOL])  # pyright: ignore[reportOptionalSubscript]
            school_url = (
                school_url if isinstance(school_url, str) and school_url else ""
            )

            try:
                async with Bakalari(school_url) as api:
                    credentials = await api.first_login(
                        user_input[CONF_USERNAME], user_input["password"]
                    )

                self._new_child["credentials"] = credentials  # pyright: ignore[reportOptionalSubscript]
                self._new_child[CONF_USERNAME] = user_input[CONF_USERNAME]  # pyright: ignore[reportOptionalSubscript]
                self._new_child[CONF_SERVER] = school_url  # pyright: ignore[reportOptionalSubscript]

            except Ex.InvalidLogin:
                return self.async_show_form(
                    step_id="login",
                    data_schema=data_schema,
                    errors={"base": "invalid_login"},
                )

            child_id, child = child_from_raw(self._new_child)
            tokens = {
                CONF_ACCESS_TOKEN: child.pop(CONF_ACCESS_TOKEN, ""),
                CONF_REFRESH_TOKEN: child.pop(CONF_REFRESH_TOKEN, ""),
            }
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

        # we have to login
        return self.async_show_form(step_id="login", data_schema=data_schema)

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

    async def async_step_reauth_school(self, user_input=None):
        """Re-authenticate after school change."""

        child_id = self._edit_school_for
        child = self.children.get(child_id)
        school = self._new_child.get(CONF_SCHOOL, "") if self._new_child else ""
        server = self._new_child.get(CONF_SERVER, "") if self._new_child else ""

        data_schema = vol.Schema(
            {
                vol.Required(
                    CONF_USERNAME,
                    default=child.get(CONF_USERNAME, "") if child else "",
                ): str,
                vol.Required("password"): str,
            }
        )

        if user_input is not None:
            try:
                async with Bakalari(server) as api:
                    credentials = await api.first_login(
                        user_input[CONF_USERNAME], user_input["password"]
                    )

                child[CONF_USERNAME] = user_input[CONF_USERNAME]
                child[CONF_ACCESS_TOKEN] = credentials.access_token or ""
                child[CONF_REFRESH_TOKEN] = credentials.refresh_token or ""
                self.children[child_id] = child

                self._edit_school_for = None
                return self.async_create_entry(
                    title="", data={CONF_CHILDREN: self.children}
                )

            except Ex.InvalidLogin:
                return self.async_show_form(
                    step_id="reauth_school",
                    data_schema=data_schema,
                    errors={"base": "invalid_login"},
                    description_placeholders={"school": school},
                )
            except Exception:
                return self.async_show_form(
                    step_id="reauth_school",
                    data_schema=data_schema,
                    errors={"base": "cannot_connect"},
                    description_placeholders={"school": school},
                )

        return self.async_show_form(
            step_id="reauth_school",
            data_schema=data_schema,
            description_placeholders={"school": school},
        )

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
