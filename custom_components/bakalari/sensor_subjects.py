"""Subjects sensor for Bakalari."""

from __future__ import annotations

from typing import Any
import unicodedata

from homeassistant.components.sensor import SensorEntity, SensorStateClass

from .children import Child
from .coordinator_subjects import BakalariSubjectsCoordinator
from .entity import BakalariEntity


def _text(value: Any) -> str:
    return "" if value is None else str(value)


def collation_key(text: str) -> tuple[str, str]:
    """Return a locale-free sort key close to Czech alphabetical order.

    Diacritics are ignored first (``Český`` sorts under ``C``, not after
    ``Z`` as plain Unicode order would), then the accented form breaks ties.
    """
    folded = text.casefold()
    stripped = "".join(
        ch
        for ch in unicodedata.normalize("NFKD", folded)
        if not unicodedata.combining(ch)
    )
    return (stripped, folded)


def _sort_key(item: dict[str, Any]) -> tuple[tuple[str, str], tuple[str, str], str]:
    """Order by name, then abbreviation, then id."""
    return (
        collation_key(_text(item.get("name"))),
        collation_key(_text(item.get("abbrev"))),
        _text(item.get("id")),
    )


def teacher_phones(teacher: dict[str, Any]) -> list[str]:
    """Return the non-empty phone numbers in the order school, mobile, home."""
    return [
        phone
        for key in ("school_phone", "mobile_phone", "home_phone")
        if (phone := _text(teacher.get(key)).strip())
    ]


def compact_teacher(teacher: Any) -> dict[str, Any] | None:
    """Return the attribute shape of a subject's teacher, ``None`` without one."""
    if not isinstance(teacher, dict) or not teacher.get("id"):
        return None
    return {
        "id": _text(teacher.get("id")),
        "name": _text(teacher.get("name")),
        "abbrev": _text(teacher.get("abbrev")),
        "email": _text(teacher.get("email")),
        "web": _text(teacher.get("web")),
        "phones": teacher_phones(teacher),
    }


def compact_subjects(snapshot: list[Any]) -> list[dict[str, Any]]:
    """Return the subjects sorted by name with their teacher contact."""
    subjects = [
        {
            "id": _text(subject.get("id")).strip(),
            "abbrev": _text(subject.get("abbrev")),
            "name": _text(subject.get("name")),
            "teacher": compact_teacher(subject.get("teacher")),
        }
        for subject in snapshot
        if isinstance(subject, dict) and subject.get("id")
    ]
    subjects.sort(key=_sort_key)
    return subjects


def compact_teachers(subjects: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return the distinct teachers of the (compacted) subjects, sorted by name.

    Every teacher lists the abbreviations of the subjects they teach in the
    order of the subjects.
    """
    by_id: dict[str, dict[str, Any]] = {}
    for subject in subjects:
        teacher = subject.get("teacher")
        if not teacher:
            continue
        entry = by_id.setdefault(
            teacher["id"],
            {
                "id": teacher["id"],
                "name": teacher["name"],
                "abbrev": teacher["abbrev"],
                "email": teacher["email"],
                "web": teacher["web"],
                "phones": list(teacher["phones"]),
                "subjects": [],
            },
        )
        label = subject["abbrev"] or subject["name"] or subject["id"]
        if label not in entry["subjects"]:
            entry["subjects"].append(label)
    teachers = list(by_id.values())
    teachers.sort(key=_sort_key)
    return teachers


class BakalariSubjectsSensor(BakalariEntity, SensorEntity):
    """Předměty of a child.

    State: number of subjects the student attends.
    """

    _attr_icon = "mdi:book-education"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _unrecorded_attributes = frozenset({"subjects", "teachers"})

    def __init__(self, coordinator: BakalariSubjectsCoordinator, child: Child) -> None:
        """Initialize the sensor for a specific child."""
        super().__init__(coordinator, child)
        self.coordinator = coordinator
        self._attr_unique_id = f"{coordinator.entry.entry_id}:{child.key}:subjects"
        self._attr_name = f"Předměty - {child.short_name}"

    def _subjects(self) -> list[dict[str, Any]]:
        return compact_subjects(self.coordinator.select_subjects(self.child.key))

    @property
    def native_value(self) -> int | None:
        """Return the number of subjects, None before the first successful fetch."""
        if not self.coordinator.has_snapshot(self.child.key):
            return None
        return len(self._subjects())

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the subjects and the teachers for cards and templates."""
        subjects = self._subjects()
        return {
            "child_key": self.child.key,
            "subjects": subjects,
            "teachers": compact_teachers(subjects),
            "last_sync_ok": bool((self.coordinator.data or {}).get("last_sync_ok")),
        }
