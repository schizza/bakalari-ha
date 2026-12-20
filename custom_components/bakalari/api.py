"""API module for Bakalari integration.

This module provides an interface to interact with the Bakalari ASYNC API.
"""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import date, datetime, timedelta
import logging
from time import time
from typing import Any, Literal, TypeVar, cast

from async_bakalari_api import (
    Absence,
    Bakalari,
    Events,
    FinalMarks,
    Homeworks,
    Komens,
    Marks,
    Measures,
    Payments,
    PredictedMark,
    Subjects,
    Substitutions,
    Timetable,
    User,
)
from async_bakalari_api.datastructure import Credentials
from async_bakalari_api.exceptions import Ex
from async_bakalari_api.homeworks import Homework
from async_bakalari_api.komens import MessageContainer
from async_bakalari_api.timetable import TimetableWeek
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util

from .const import (
    CONF_ACCESS_TOKEN,
    CONF_CHILDREN,
    CONF_CREDENTIALS,
    CONF_NAME,
    CONF_REFRESH_TOKEN,
    CONF_SERVER,
    CONF_SURNAME,
    CONF_USER_ID,
    CONF_USERNAME,
    RATE_LIMIT_EXCEEDED,
    ChildRecord,
)
from .utils import redact_child_info, school_year_bounds

_LOGGER = logging.getLogger(__name__)

# The substitutions window starts this many days before today; the server
# always returns 14 days from the start date.
SUBSTITUTIONS_DAYS_BACK = 2
_fetch_lock: asyncio.Lock = asyncio.Lock()
_entry_update_lock: asyncio.Lock = asyncio.Lock()

_reauth_state_lock: asyncio.Lock = asyncio.Lock()
_reauth_state: dict[str, float] = {}


T = TypeVar("T")


class BakalariClient:
    """API client for Bakalari."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, child_id: str):
        """Initialize the BakalariClient.

        Args:
            hass (HomeAssistant): The Home Assistant instance.
            entry (ConfigEntry): The configuration entry.
            child_id (str): child id

        """

        self.hass: HomeAssistant = hass
        self.entry: ConfigEntry[Any] = entry
        self.child_id: str = child_id
        self.lib: Bakalari | None = None
        self._lib_lock = asyncio.Lock()
        self._save_lock = asyncio.Lock()
        self._last_tokens: tuple[str, str] | None = None

        _LOGGER.debug(
            "[class=%s module=%s] Created BakalariClient instance for child_id=%s",
            self.__class__.__name__,
            __name__,
            self.child_id,
            stacklevel=2,
        )

    def api_call(
        *,
        label: str,
        reauth_reason: str | None = None,
        default: T,
        use_lock: bool = True,
    ) -> Callable[[Callable[..., Awaitable[T]]], Callable[..., Awaitable[T]]]:
        """Decorate API call.

        Decorated function must have (self, lib, *args, **kwargs) -> Awaitable[T] signature.
        `lib` is Bakalari instance
        """

        def _decorator(fn: Callable[..., Awaitable[T]]) -> Callable[..., Awaitable[T]]:
            async def _wrapper(self, *args: Any, **kwargs: Any) -> T:
                async def _callable_fn(lib) -> T:
                    return await fn(self, lib, *args, **kwargs)

                return await self._api_call(
                    label=label,
                    reauth_reason=reauth_reason,
                    default=default,
                    use_lock=use_lock,
                    callable_fn=_callable_fn,
                )

            return _wrapper

        return _decorator

    async def _api_call(
        self,
        *,
        label: str,
        reauth_reason: str | None = None,
        default: T,
        use_lock: bool = True,
        callable_fn: Callable[[Bakalari], Awaitable[T]] | None = None,
    ) -> T:
        """Wrap a single callable(lib) API operation with auth, error handling and token persistence."""

        async def _execute() -> T:
            _lib = await self._is_lib()
            if _lib is None:
                _LOGGER.error(
                    "[class=%s module=%s] Lib is not available for %s",
                    self.__class__.__name__,
                    __name__,
                    label,
                )
                await self._reset_tokens_and_client()
                await self._start_reauth(reauth_reason or "")
                return default

            try:
                if callable_fn is None:
                    raise ValueError("callable_fn must be provided")
                return await callable_fn(_lib)
            except (
                Ex.RefreshTokenRedeemd,
                Ex.RefreshTokenExpired,
                Ex.InvalidToken,
                Ex.InvalidRefreshToken,
            ) as err:
                _LOGGER.error(
                    "[class=%s module=%s] Authentication error while %s for child_id=%s: %s",
                    self.__class__.__name__,
                    __name__,
                    label,
                    self.child_id,
                    err,
                )
                await self._reset_tokens_and_client()
                await self._start_reauth(reauth_reason or "Invalid credentials")
                return default
            except Exception as e:
                _LOGGER.error(
                    "[class=%s module=%s] Failed while %s: %s",
                    self.__class__.__name__,
                    __name__,
                    label,
                    e,
                )
                _LOGGER.error(RATE_LIMIT_EXCEEDED)
                return default
            finally:
                await self._save_tokens_if_changed()

        if use_lock:
            async with _fetch_lock:
                return await _execute()
        return await _execute()

    def _current_entry(self) -> ConfigEntry:
        """Get the current config entry."""
        return (
            self.hass.config_entries.async_get_entry(self.entry.entry_id) or self.entry
        )

    def _current_child(self) -> ChildRecord:
        """Get the current child record."""

        entry = self._current_entry()
        return cast(
            ChildRecord,
            {
                **entry.options[CONF_CHILDREN][self.child_id],
                **entry.data.get(CONF_CREDENTIALS, {}).get(self.child_id, {}),
            },
        )

    def _validate_child_tokens(self, child: ChildRecord) -> bool:
        """Validate child tokens."""

        if not child.get(CONF_ACCESS_TOKEN) and not child.get(CONF_REFRESH_TOKEN):
            _LOGGER.error(
                "[class=%s module=%s] Child (child_id=%s) must have valid access and refresh tokens",
                self.__class__.__name__,
                __name__,
                child.get(CONF_USER_ID),
            )
            return False
        return True

    async def _is_lib(self) -> Bakalari | None:
        """Check if we have Bakalari initialized, otherwise create new instance of Bakalari for the child."""
        child = self._current_child()
        server = child.get(CONF_SERVER)

        if self.lib is None:
            async with self._lib_lock:
                if self.lib is None:
                    if not self._validate_child_tokens(child):
                        return None

                    cred: Credentials = Credentials.create_from_json(
                        data={
                            "user_id": child.get(CONF_USER_ID),
                            "username": child.get(CONF_USERNAME),
                            "access_token": child.get(CONF_ACCESS_TOKEN),
                            "refresh_token": child.get(CONF_REFRESH_TOKEN),
                        }
                    )

                    session = async_get_clientsession(self.hass)
                    self.lib = Bakalari(
                        server=server, credentials=cred, session=session
                    )
                    _LOGGER.debug(
                        "[class=%s module=%s] Bakalari library instance created for child_id=%s With parameters: %s",
                        self.__class__.__name__,
                        __name__,
                        self.child_id,
                        redact_child_info(child),
                        stacklevel=2,
                    )

        self._last_tokens = self._snapshot_tokens()

        if not self._validate_child_tokens(child):
            _LOGGER.error(
                "[class=%s module=%s] Bakalari instance for child_id=%s exists, but without valid tokens provided! This should not happen!",
                self.__class__.__name__,
                __name__,
                child.get(CONF_USER_ID),
            )
            return None

        _LOGGER.debug(
            "[class=%s module=%s] Bakalari library instance already exists. Reusing current [child_id: %s, username: %s]",
            self.__class__.__name__,
            __name__,
            self.child_id,
            self.lib.credentials.username,
        )
        return self.lib

    async def _reset_tokens_and_client(self) -> None:
        """Reset stored tokens in entry and drop API client to force re-login."""
        async with _entry_update_lock:
            entry = self._current_entry()
            if self.child_id in entry.options.get(CONF_CHILDREN, {}):
                credentials = dict(entry.data.get(CONF_CREDENTIALS, {}))
                credentials[self.child_id] = {
                    CONF_ACCESS_TOKEN: "",
                    CONF_REFRESH_TOKEN: "",
                }
                self.hass.config_entries.async_update_entry(
                    entry, data={**entry.data, CONF_CREDENTIALS: credentials}
                )
        self._last_tokens = None
        self.lib = None
        _LOGGER.warning(
            "[class=%s module=%s] Cleared tokens and reset client for child_id=%s; reauth required.",
            self.__class__.__name__,
            __name__,
            self.child_id,
        )

    def _reauth_key(self) -> str:
        return f"{self.entry.entry_id}:{self.child_id}"

    async def _should_request_reauth(self) -> bool:
        key = self._reauth_key()
        async with _reauth_state_lock:
            last = _reauth_state.get(key)
            return last is None

    async def _mark_reauth_requested(self) -> None:
        key = self._reauth_key()
        async with _reauth_state_lock:
            _reauth_state[key] = time()

    async def _clear_reauth_flag(self) -> None:
        key = self._reauth_key()
        async with _reauth_state_lock:
            if key in _reauth_state:
                del _reauth_state[key]

    async def _start_reauth(self, reason: str) -> None:
        """Start Home Assistant reauth flow for this entry."""
        try:
            if not await self._should_request_reauth():
                _LOGGER.warning(
                    "[class=%s module=%s] Reauthentication already requested for child_id=%s, skipping duplicate (reason: %s).",
                    self.__class__.__name__,
                    __name__,
                    self.child_id,
                    reason,
                )
                return
            await self._mark_reauth_requested()
            self.hass.async_create_task(
                self.hass.config_entries.flow.async_init(
                    self.entry.domain,
                    context={"source": SOURCE_REAUTH, "entry_id": self.entry.entry_id},
                    data={
                        "entry_id": self.entry.entry_id,
                        "child_id": self.child_id,
                        "server": self._current_child().get(CONF_SERVER),
                        "username": self._current_child().get(CONF_USERNAME),
                        "displayName": f"{self._current_child().get(CONF_NAME)} {self._current_child().get(CONF_SURNAME)}",
                        "reason": reason,
                    },
                )
            )
        except Exception:  # noqa: BLE001
            _LOGGER.exception(
                "[class=%s module=%s] Failed to start reauth flow for child_id=%s",
                self.__class__.__name__,
                __name__,
                self.child_id,
            )
            await self._clear_reauth_flag()

    def _snapshot_tokens(self) -> tuple[Any, Any] | None:
        """Snapshot tokens."""

        if not self.lib or not getattr(self.lib, "credentials", None):
            _LOGGER.error(
                "[class=%s module=%s]  No library or credentials available.",
                self.__class__.__name__,
                __name__,
            )
            return None
        cred = self.lib.credentials
        _LOGGER.debug(
            "[class=%s module=%s] Snapshot tokens for child_id=%s:",
            self.__class__.__name__,
            __name__,
            self.child_id,
        )
        return (
            getattr(cred, CONF_ACCESS_TOKEN, None),
            getattr(cred, CONF_REFRESH_TOKEN, None),
        )

    def _tokens_changed(self) -> bool:
        """Verify token change."""

        current = self._snapshot_tokens()
        return bool(current and current != self._last_tokens)

    async def _save_tokens_if_changed(self) -> None:
        """Save tokens if changed."""

        # tokens did not change, nothing to do
        if not self._tokens_changed():
            return

        # tokens changed, use global lock to avoid race conditions
        async with _entry_update_lock:
            if not self._tokens_changed():
                return
            cred = self.lib.credentials  # use current credentials

            entry = self._current_entry()
            if self.child_id not in entry.options.get(CONF_CHILDREN, {}):
                # The child was removed while a fetch was in flight.
                return
            credentials = dict(entry.data.get(CONF_CREDENTIALS, {}))
            tokens = {
                CONF_ACCESS_TOKEN: cred.access_token or "",
                CONF_REFRESH_TOKEN: cred.refresh_token or "",
            }
            credentials[self.child_id] = tokens
            self.hass.config_entries.async_update_entry(
                entry, data={**entry.data, CONF_CREDENTIALS: credentials}
            )
            self._last_tokens = (cred.access_token or "", cred.refresh_token or "")
            _LOGGER.debug(
                "[class=%s module=%s]: Saved tokens on change for child_id=%s (%s)",
                self.__class__.__name__,
                __name__,
                self.child_id,
                redact_child_info(tokens),
            )
        await self._clear_reauth_flag()

    #
    #  ------ API methods -------
    #
    @api_call(label="Messages", reauth_reason="Messages", default=[], use_lock=True)
    async def async_get_messages(self, lib) -> list[MessageContainer]:
        """Get messages from Bakalari API."""

        today = datetime.today().date()

        start_of_school_year, _ = school_year_bounds(today)

        _LOGGER.debug(
            "[class=%s module=%s] Fetching messages for child_id=%s",
            self.__class__.__name__,
            __name__,
            self.child_id,
        )

        _komens = Komens(lib)
        await _komens.fetch_messages()

        data = _komens.messages.get_messages_by_date(start_of_school_year, today)

        _LOGGER.debug(
            "[class=%s module=%s] Messages for child_id %s: %s",
            self.__class__.__name__,
            __name__,
            self.child_id,
            data,
        )
        return data

    @api_call(label="Noticeboard", reauth_reason="Noticeboard", default=[])
    async def async_fetch_noticeboard(self, lib) -> list[MessageContainer]:
        """Fetch noticeboard messages."""

        _LOGGER.debug(
            "[class=%s module=%s] Fetching noticeboard messages.",
            self.__class__.__name__,
            __name__,
        )

        _noticeboard = Komens(lib)
        messages = await _noticeboard.fetch_noticeboard()

        today = datetime.today().date()
        start_of_school_year, _ = school_year_bounds(today)

        if messages.count_messages():
            return messages.get_messages_by_date(start_of_school_year, today)

        return []

    @api_call(
        label="Homeworks",
        reauth_reason="Homeworks",
        default=cast(tuple[list[Homework], int] | None, None),
    )
    async def async_get_homeworks(
        self, lib, days_back: int
    ) -> tuple[list[Homework], int] | None:
        """Fetch homeworks assigned or due in the last `days_back` days or later, and the active count.

        Returns None when the fetch fails.
        """

        today = dt_util.now().date()
        # The server defaults `to` to tomorrow, which drops older homeworks due later
        _, end_of_school_year = school_year_bounds(today)

        _LOGGER.debug(
            "[class=%s module=%s] Fetching homeworks for child_id=%s",
            self.__class__.__name__,
            __name__,
            self.child_id,
        )

        _homeworks = Homeworks(lib)
        items = await _homeworks.fetch_homeworks(
            from_date=today - timedelta(days=days_back), to_date=end_of_school_year
        )
        count = await _homeworks.count_actual()
        return list(items), count

    @api_call(label="Set homework finished", reauth_reason="Homeworks", default=False)
    async def async_set_homework_finished(
        self, lib, homework_id: str, finished: bool
    ) -> bool:
        """Mark homework as finished or unfinished.

        Returns True when the server accepts the change.
        """

        _LOGGER.debug(
            "[class=%s module=%s] Setting homework %s finished=%s for child_id=%s",
            self.__class__.__name__,
            __name__,
            homework_id,
            finished,
            self.child_id,
        )

        return await Homeworks(lib).set_finished(homework_id, finished=finished)

    @api_call(
        label="pemanent timetable",
        reauth_reason="permanent timetable",
        default=TimetableWeek(),
    )
    async def async_get_timetable_permanent(self, lib) -> TimetableWeek:
        """Fetch permanent timetable."""
        _LOGGER.debug(
            "[class=%s module=%s] Fetching permanent timetable.",
            self.__class__.__name__,
            __name__,
        )
        _timetable = Timetable(lib)
        return await _timetable.fetch_permanent()

    @api_call(
        label="async_get_timetable_actual",
        reauth_reason="get_timetable_actual",
        default=TimetableWeek(),
    )
    async def async_get_timetable_actual(
        self,
        lib,
        for_date: datetime | date | None = None,
    ) -> TimetableWeek:
        """Fetch actual timetable for a specific date."""

        _LOGGER.debug(
            "[class=%s module=%s]: Fetching actual timetable. (for_date=%s",
            self.__class__.__name__,
            __name__,
            for_date,
        )

        _timetable = Timetable(lib)
        return await _timetable.fetch_actual(for_date)

    @api_call(
        label="get_marks_snapshot",
        default=({"subjects": {}, "marks_grouped": {}, "marks_flat": []}, {}),
        reauth_reason="get_marks_snapshoot",
    )
    async def async_get_marks_snapshot(
        self,
        lib,
        *,
        date_from: datetime | date | None = None,
        date_to: datetime | date | None = None,
        subject_id: str | None = None,
        to_dict: bool = True,
        order: Literal["asc", "desc"] = "desc",
    ) -> tuple[dict[str, Any], dict[str, str]]:
        """Get snapshot of marks (subjects, grouped, flat) using new API."""

        # Normalize date inputs to datetime (library expects datetime)
        df = None
        dt_to = None
        if date_from is not None:
            if isinstance(date_from, datetime):
                df = date_from
            else:
                df = datetime.combine(date_from, datetime.min.time())
        if date_to is not None:
            if isinstance(date_to, datetime):
                dt_to = date_to
            else:
                dt_to = datetime.combine(date_to, datetime.min.time())

        _LOGGER.debug(
            "[class=%s module=%s] Fetching marks snapshot (from=%s to=%s subject_id=%s order=%s)",
            self.__class__.__name__,
            __name__,
            df,
            dt_to,
            subject_id,
            order,
        )

        _marks = Marks(lib)
        await _marks.fetch_marks()
        _snapshot = await _marks.get_snapshot(
            date_from=df,
            date_to=dt_to,
            subject_id=subject_id,
            order=order,
            to_dict=to_dict,
        )
        _all_marks_summary = await _marks.get_all_marks_summary()

        return (dict(_snapshot), _all_marks_summary)

    @api_call(label="Sign all marks", default=None)
    async def async_sign_marks(self, lib, subjects: list[str]):
        """Sign all marks."""

        _LOGGER.debug(
            "[class=%s module=%s] Called sign all marks endpoint.",
            self.__class__.__name__,
            __name__,
        )

        marks = Marks(lib)
        await marks.async_sign_marks(subjects)

    @api_call(label="Mark message as read", default=None)
    async def message_mark_as_read(self, lib, mid: str):
        """Mark message as read.

        Call API clients mark message as read function.
        """
        _LOGGER.debug(
            "[class=%s module=%s] Called mark message as read endpoint.",
            self.__class__.__name__,
            __name__,
        )
        komens: Komens = Komens(lib)
        await komens.message_mark_read(mid)

    @api_call(label="Absence", reauth_reason="Absence", default={})
    async def async_get_absence(self, lib) -> dict[str, Any]:
        """Fetch the student's absence as a JSON-friendly snapshot.

        Returns ``AbsenceReport.as_dict()``; an empty dict when the call failed.
        """
        _LOGGER.debug(
            "[class=%s module=%s] Fetching absence for child_id=%s",
            self.__class__.__name__,
            __name__,
            self.child_id,
        )
        report = await Absence(lib).fetch()
        return report.as_dict()

    # -------- Modules added with library 0.13.0 --------

    @api_call(label="User", reauth_reason="User", default={})
    async def async_get_user_info(self, lib) -> dict[str, Any]:
        """Fetch the user profile with the enabled modules and rights.

        Returns ``UserInfo.as_dict()``; an empty dict when the call failed.
        """
        _LOGGER.debug(
            "[class=%s module=%s] Fetching user info for child_id=%s",
            self.__class__.__name__,
            __name__,
            self.child_id,
        )
        return (await User(lib).fetch()).as_dict()

    @api_call(label="Student at school", default=cast(bool | None, None))
    async def async_get_student_at_school(self, lib) -> bool | None:
        """Return whether the student is at school right now (access system).

        ``None`` when the call failed, for example because the school has no
        access system module.
        """
        return await User(lib).student_at_school()

    @api_call(label="Substitutions", reauth_reason="Substitutions", default={})
    async def async_get_substitutions(self, lib) -> dict[str, Any]:
        """Fetch the timetable changes for a rolling 14-day window.

        The server returns 14 days from the ``from`` date, so the window starts
        the day before yesterday and reaches 11 days ahead regardless of the
        weekday. Returns ``SubstitutionReport.as_dict()``; an empty dict when
        the call failed.
        """
        from_date = dt_util.now().date() - timedelta(days=SUBSTITUTIONS_DAYS_BACK)
        _LOGGER.debug(
            "[class=%s module=%s] Fetching substitutions for child_id=%s from %s",
            self.__class__.__name__,
            __name__,
            self.child_id,
            from_date,
        )
        return (await Substitutions(lib).fetch(from_date=from_date)).as_dict()

    @api_call(
        label="Events",
        reauth_reason="Events",
        default=cast(list[dict[str, Any]] | None, None),
    )
    async def async_get_events(self, lib) -> list[dict[str, Any]] | None:
        """Fetch the school events relevant to the child for the school year.

        Returns ``EventList.json()``; ``None`` when the call failed.
        """
        _LOGGER.debug(
            "[class=%s module=%s] Fetching events for child_id=%s",
            self.__class__.__name__,
            __name__,
            self.child_id,
        )
        return (await Events(lib).fetch_my()).json()

    @api_call(
        label="Subjects",
        reauth_reason="Subjects",
        default=cast(list[dict[str, Any]] | None, None),
    )
    async def async_get_subjects(self, lib) -> list[dict[str, Any]] | None:
        """Fetch the subjects with the teacher contacts.

        Returns ``SubjectList.json()``; ``None`` when the call failed.
        """
        _LOGGER.debug(
            "[class=%s module=%s] Fetching subjects for child_id=%s",
            self.__class__.__name__,
            __name__,
            self.child_id,
        )
        return (await Subjects(lib).fetch()).json()

    @api_call(
        label="Measures",
        reauth_reason="Measures",
        default=cast(list[dict[str, Any]] | None, None),
    )
    async def async_get_measures(self, lib) -> list[dict[str, Any]] | None:
        """Fetch the pedagogical measures (praises and reprimands).

        Returns ``MeasureList.json()`` newest first; ``None`` when the call
        failed.
        """
        _LOGGER.debug(
            "[class=%s module=%s] Fetching measures for child_id=%s",
            self.__class__.__name__,
            __name__,
            self.child_id,
        )
        return (await Measures(lib).fetch()).json()

    @api_call(
        label="Final marks",
        reauth_reason="Final marks",
        default=cast(list[dict[str, Any]] | None, None),
    )
    async def async_get_final_marks(self, lib) -> list[dict[str, Any]] | None:
        """Fetch the certificates (final marks) of the whole study.

        Returns ``CertificateTerms.json()`` oldest first; ``None`` when the call
        failed.
        """
        _LOGGER.debug(
            "[class=%s module=%s] Fetching final marks for child_id=%s",
            self.__class__.__name__,
            __name__,
            self.child_id,
        )
        return (await FinalMarks(lib).fetch()).json()

    @api_call(label="Payments", reauth_reason="Payments", default={})
    async def async_get_classfund(self, lib) -> dict[str, Any]:
        """Fetch the class fund: summary, monthly items and payment info.

        Returns ``{"summary": {...}, "fund": ClassFund.as_dict(), "payment_info":
        {...} | None}``; an empty dict when the summary or the items failed.
        The payment info is optional, schools without it return an error.
        """
        _LOGGER.debug(
            "[class=%s module=%s] Fetching class fund for child_id=%s",
            self.__class__.__name__,
            __name__,
            self.child_id,
        )
        payments = Payments(lib)
        summary = await payments.fetch_summary()
        fund = await payments.fetch_classfund(sort="desc")
        payment_info: dict[str, Any] | None
        try:
            payment_info = (await payments.fetch_payment_info()).as_dict()
        except Ex.BadRequestException:
            payment_info = None
        return {
            "summary": {
                "student_name_with_class": summary.student_name_with_class,
                "balance": summary.balance,
                "spent": summary.spent,
            },
            "fund": fund.as_dict(),
            "payment_info": payment_info,
        }

    @api_call(label="What-if", default=cast(dict[str, Any] | None, None))
    async def async_what_if(
        self, lib, subject_id: str, marks: list[tuple[str, int]]
    ) -> dict[str, Any] | None:
        """Ask the server for the subject average with extra predicted marks.

        ``marks`` are ``(mark_text, weight)`` pairs. Returns
        ``WhatIfResult.as_dict()``; ``None`` when the call failed.
        """
        _LOGGER.debug(
            "[class=%s module=%s] What-if for child_id=%s subject=%s marks=%s",
            self.__class__.__name__,
            __name__,
            self.child_id,
            subject_id,
            marks,
        )
        _marks = Marks(lib)
        await _marks.fetch_marks()
        result = await _marks.what_if(
            subject_id, [PredictedMark(text, weight=weight) for text, weight in marks]
        )
        return result.as_dict()
