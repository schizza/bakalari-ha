"""Stand-ins for the async_bakalari_api classes the integration instantiates.

They let a config entry go through the real ``async_setup_entry`` without any
network access. Patch them in with the ``fake_api`` fixture from ``conftest``.
"""

from __future__ import annotations

from typing import Any

from async_bakalari_api.absence import Absence as RealAbsence
from async_bakalari_api.events import Events as RealEvents
from async_bakalari_api.final_marks import FinalMarks as RealFinalMarks
from async_bakalari_api.measures import Measures as RealMeasures
from async_bakalari_api.payments import Payments as RealPayments
from async_bakalari_api.subjects import Subjects as RealSubjects
from async_bakalari_api.substitutions import Substitutions as RealSubstitutions
from async_bakalari_api.timetable import TimetableWeek
from async_bakalari_api.user import User as RealUser

PAYLOAD: dict[str, Any] = {}

# Raw server payloads of the modules added in 1.10, keyed by module. Each fake
# below runs the real library parser on its entry, so tests feed the same JSON
# the server sends. Reset the entries you use in a fixture.
PAYLOADS: dict[str, Any] = {}

# A school with every module the integration knows about.
DEFAULT_USER_PAYLOAD: dict[str, Any] = {
    "UserUID": "1/child",
    "Class": {"Id": "1W", "Abbrev": "6.B", "Name": ""},
    "FullName": "Svoboda Matyáš, 6.B",
    "SchoolOrganizationName": "Testovací škola",
    "SchoolType": "BasicSchool",
    "UserType": "parents",
    "UserTypeText": "rodič",
    "StudyYear": 6,
    "EnabledModules": [
        {"Module": "Komens", "Rights": ["ShowReceivedMessages"]},
        {"Module": "Absence", "Rights": ["ShowAbsence"]},
        {"Module": "Events", "Rights": ["ShowEvents"]},
        {"Module": "Marks", "Rights": ["ShowMarks"]},
        {"Module": "Timetable", "Rights": ["ShowTimetable"]},
        {"Module": "Substitutions", "Rights": ["ShowSubstitutions"]},
        {"Module": "Subjects", "Rights": ["ShowSubjects"]},
        {"Module": "Homeworks", "Rights": ["ShowHomeworks"]},
    ],
}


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


class FakeUser:
    """User client parsing ``PAYLOADS["user"]`` (a full-featured school by default)."""

    def __init__(self, lib: FakeLib) -> None:
        """Keep the lib."""
        self.lib = lib

    async def fetch(self):
        """Parse the current payload."""
        return RealUser.parse(PAYLOADS.get("user") or DEFAULT_USER_PAYLOAD)

    async def student_at_school(self) -> bool:
        """Return the scripted presence flag."""
        value = PAYLOADS.get("student_at_school")
        if value is None:
            msg = "student-at-school not available"
            raise LookupError(msg)
        return bool(value)


class FakeSubstitutions:
    """Substitutions client parsing ``PAYLOADS["substitutions"]``."""

    def __init__(self, lib: FakeLib) -> None:
        """Keep the lib."""
        self.lib = lib

    async def fetch(self, from_date: Any = None):
        """Parse the current payload."""
        return RealSubstitutions.parse(PAYLOADS.get("substitutions") or {"Changes": []})


class FakeEvents:
    """Events client parsing ``PAYLOADS["events"]``."""

    def __init__(self, lib: FakeLib) -> None:
        """Keep the lib."""
        self.lib = lib

    async def fetch_my(self, from_date: Any = None):
        """Parse the current payload."""
        return RealEvents.parse(PAYLOADS.get("events") or {"Events": []})

    fetch_all = fetch_public = fetch_my


class FakeSubjects:
    """Subjects client parsing ``PAYLOADS["subjects"]``."""

    def __init__(self, lib: FakeLib) -> None:
        """Keep the lib."""
        self.lib = lib

    async def fetch(self):
        """Parse the current payload."""
        return RealSubjects.parse(PAYLOADS.get("subjects") or {"Subjects": []})


class FakeMeasures:
    """Measures client parsing ``PAYLOADS["measures"]``."""

    def __init__(self, lib: FakeLib) -> None:
        """Keep the lib."""
        self.lib = lib

    async def fetch(self):
        """Parse the current payload."""
        return RealMeasures.parse(
            PAYLOADS.get("measures") or {"PedagogicalMeasures": []}
        )


class FakeFinalMarks:
    """Final marks client parsing ``PAYLOADS["final_marks"]``."""

    def __init__(self, lib: FakeLib) -> None:
        """Keep the lib."""
        self.lib = lib

    async def fetch(self):
        """Parse the current payload."""
        return RealFinalMarks.parse(
            PAYLOADS.get("final_marks") or {"CertificateTerms": []}
        )


class FakePayments:
    """Payments client parsing ``PAYLOADS["payments_*"]``."""

    def __init__(self, lib: FakeLib) -> None:
        """Keep the lib."""
        self.lib = lib

    async def fetch_summary(self):
        """Parse the summary payload."""
        return RealPayments.parse_summary(PAYLOADS.get("payments_summary") or {})

    async def fetch_classfund(self, sort: Any = None, search: Any = None):
        """Parse the class fund payload."""
        return RealPayments.parse_classfund(
            PAYLOADS.get("payments_classfund") or {"ClassFundItems": []}
        )

    async def fetch_payment_info(self):
        """Parse the payment info payload."""
        return RealPayments.parse_payment_info(PAYLOADS.get("payments_info") or {})
