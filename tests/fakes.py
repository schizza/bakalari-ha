"""Stand-ins for the async_bakalari_api classes the integration instantiates.

They let a config entry go through the real ``async_setup_entry`` without any
network access. Patch them in with the ``fake_api`` fixture from ``conftest``.
"""

from __future__ import annotations

from typing import Any

from async_bakalari_api.absence import Absence as RealAbsence
from async_bakalari_api.timetable import TimetableWeek

PAYLOAD: dict[str, Any] = {}


class FakeLib:
    """Stand-in for async_bakalari_api.Bakalari."""

    def __init__(self, *, server=None, credentials=None, session=None, **_: Any):
        """Store what the client passes in."""
        self.server = server
        self.credentials = credentials
        self.session = session


class FakeMessages:
    """Empty Komens message container."""

    def count_messages(self) -> int:
        """No messages."""
        return 0

    def get_messages_by_date(self, *_: Any) -> list[Any]:
        """No messages."""
        return []


class FakeKomens:
    """Komens without messages."""

    def __init__(self, lib: FakeLib) -> None:
        """Keep the lib."""
        self.lib = lib
        self.messages = FakeMessages()

    async def fetch_messages(self) -> None:
        """Nothing to fetch."""

    async def fetch_noticeboard(self) -> FakeMessages:
        """Nothing on the noticeboard."""
        return FakeMessages()


class FakeTimetable:
    """Empty timetable."""

    def __init__(self, lib: FakeLib) -> None:
        """Keep the lib."""
        self.lib = lib

    async def fetch_permanent(self) -> TimetableWeek:
        """Empty week."""
        return TimetableWeek()

    async def fetch_actual(self, _d: Any) -> TimetableWeek:
        """Empty week."""
        return TimetableWeek()


class FakeMarks:
    """No marks."""

    def __init__(self, lib: FakeLib) -> None:
        """Keep the lib."""
        self.lib = lib

    async def fetch_marks(self) -> None:
        """Nothing to fetch."""

    async def get_snapshot(self, **_: Any) -> dict[str, Any]:
        """Empty snapshot."""
        return {"subjects": {}, "marks_grouped": {}, "marks_flat": []}

    async def get_all_marks_summary(self) -> dict[str, str]:
        """Empty summary."""
        return {}


class FakeAbsence:
    """Absence client that parses the module-level PAYLOAD with the real parser."""

    def __init__(self, lib: FakeLib) -> None:
        """Keep the lib."""
        self.lib = lib

    async def fetch(self):
        """Parse the current payload."""
        return RealAbsence.parse(PAYLOAD)
