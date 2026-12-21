"""Stand-ins for the async_bakalari_api classes the integration instantiates.

They let a config entry go through the real ``async_setup_entry`` without any
network access. Patch them in with the ``fake_api`` fixture from ``conftest``.
"""

from __future__ import annotations

from typing import Any

from async_bakalari_api.absence import Absence as RealAbsence
from async_bakalari_api.events import Events as RealEvents
from async_bakalari_api.exceptions import Ex
from async_bakalari_api.final_marks import FinalMarks as RealFinalMarks
from async_bakalari_api.marks import Marks as RealMarks
from async_bakalari_api.marks import SubjectsBase, WhatIfResult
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

# (subject_id, predicted marks) of every ``FakeMarks.what_if`` call.
WHAT_IF_CALLS: list[tuple[str, list[Any]]] = []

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


def user_payload(*extra_modules: dict[str, Any]) -> dict[str, Any]:
    """Return the default school profile with ``extra_modules`` added.

    Each module is ``{"Module": name, "Rights": [...]}`` as the server sends it.
    """
    return {
        **DEFAULT_USER_PAYLOAD,
        "EnabledModules": [*DEFAULT_USER_PAYLOAD["EnabledModules"], *extra_modules],
    }


# Raw server payloads from the upstream API documentation.
CLASSFUND_PAYLOAD: dict[str, Any] = {
    "MonthlyData": [
        {
            "Date": "2024-09-01T00:00:00+02:00",
            "MonthlyBalance": 160,
            "Items": [
                {
                    "Description": "Kino 1.A",
                    "Date": "2024-09-04T00:00:00+02:00",
                    "Amount": -40,
                },
                {
                    "Description": "Příjem z banky (Jana Nováková)",
                    "Date": "2024-09-02T00:00:00+02:00",
                    "Amount": 200,
                },
            ],
        },
        {
            "Date": "2024-08-01T00:00:00+02:00",
            "MonthlyBalance": -50,
            "Items": [
                {
                    "Description": "Pracovní sešit Chemie 1",
                    "Date": "2024-08-29T00:00:00+02:00",
                    "Amount": -400,
                },
                {
                    "Description": "Příjem z banky (Jan Novák)",
                    "Date": "2024-08-01T00:00:00+02:00",
                    "Amount": 350,
                },
            ],
        },
    ]
}

PAYMENT_INFO_PAYLOAD: dict[str, Any] = {
    "Instructions": "Pro platbu do třídního fondu použijte níže uvedený bankovní účet.",
    "BankAccount": "76327632/0300",
    "VariableSymbol": 123456789,
    "SpecificSymbol": 1111,
    "Amount": 0,
    "Message": "1.A  Novák Jan třídní fond",
}

WHAT_IF_PAYLOAD: dict[str, Any] = {
    "Marks": [
        {
            "MarkDate": "2020-01-28T00:00:00+01:00",
            "Caption": "Májovci + R + L",
            "MarkText": "3",
            "Weight": 5,
            "SubjectId": "28",
            "IsPoints": False,
            "Id": "BNMPSLI70(",
            "PointsText": "",
            "MaxPoints": 0,
        },
        {
            "MarkDate": "2020-02-13T00:00:00+01:00",
            "Caption": "D - Nedlouho po zahájení",
            "MarkText": "3-",
            "Weight": 3,
            "SubjectId": "28",
            "IsPoints": False,
            "Id": "BNMVP:T:1N",
            "PointsText": "",
            "MaxPoints": 0,
        },
        {
            "MarkDate": "2020-02-21T15:34:12+01:00",
            "Caption": None,
            "MarkText": "1",
            "Weight": 3,
            "SubjectId": "28",
            "IsPoints": False,
            "Id": None,
            "PointsText": "",
            "MaxPoints": 0,
        },
    ],
    "Subject": {"Id": "28", "Abbrev": "ČJL ", "Name": "Český jazyk a literatura"},
    "AverageText": "2,59 ",
    "TemporaryMark": "",
    "SubjectNote": "",
    "TemporaryMarkNote": "",
    "PointsOnly": False,
    "MarkPredictionEnabled": True,
}

SUBJECTS_PAYLOAD: dict[str, dict[str, Any]] = {
    "28": {"abbr": "ČJL", "name": "Český jazyk a literatura"},
    "31": {"abbr": "M", "name": "Matematika"},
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
    """Marks client without marks; subjects and the predictor are scripted.

    ``PAYLOADS["marks_subjects"]`` lists the known subjects as
    ``{id: {"abbr", "name"}}``. ``PAYLOADS["what_if"]`` is the raw server
    answer of ``/api/3/marks/what-if``; ``None`` (or missing) simulates the
    403 the server sends when the predictor is disabled for the subject.
    """

    def __init__(self, lib: FakeLib) -> None:
        """Keep the lib."""
        self.lib = lib
        self.what_if_calls: list[tuple[str, list[Any]]] = []

    @staticmethod
    def _subjects() -> dict[str, dict[str, Any]]:
        return PAYLOADS.get("marks_subjects") or {}

    async def fetch_marks(self) -> None:
        """Nothing to fetch."""

    async def get_snapshot(self, **_: Any) -> dict[str, Any]:
        """Snapshot with the scripted subjects and no marks."""
        subjects = {
            sid: {
                "id": sid,
                "abbr": s["abbr"],
                "name": s["name"],
                "average_text": "",
                "points_only": False,
            }
            for sid, s in self._subjects().items()
        }
        return {"subjects": subjects, "marks_grouped": {}, "marks_flat": []}

    async def get_all_marks_summary(self) -> dict[str, str]:
        """Empty summary."""
        return {}

    async def what_if(self, subject_id: str, new_marks: Any) -> WhatIfResult:
        """Parse ``PAYLOADS["what_if"]`` with the real parser."""
        marks = list(new_marks)
        self.what_if_calls.append((subject_id, marks))
        WHAT_IF_CALLS.append((subject_id, marks))
        raw = PAYLOADS.get("what_if")
        if raw is None:
            msg = "403 Forbidden: An error has occurred."
            raise Ex.BadRequestException(msg)
        meta = self._subjects().get(subject_id) or {"abbr": "?", "name": "?"}
        subject = SubjectsBase(
            id=subject_id,
            abbr=meta["abbr"],
            name=meta["name"],
            average_text="",
            points_only=False,
        )
        return RealMarks(self.lib)._parse_what_if(raw, subject)  # pyright: ignore[reportArgumentType]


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
        """Parse the current payload, remembering the requested window start."""
        PAYLOADS["substitutions_from_date"] = from_date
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
        """Parse the payment info payload; without one the school has none."""
        raw = PAYLOADS.get("payments_info")
        if raw is None:
            msg = "400 Bad Request"
            raise Ex.BadRequestException(msg)
        return RealPayments.parse_payment_info(raw)
