"""FinalMarks sensor for Bakalari.

The attributes stay compact on purpose: the recorder drops attributes over
16 KB (issue #55), and a student has a dozen terms with a dozen marks each.
Only the latest closed and the current open term carry the full mark rows,
the other terms are reduced to ``{abbrev: mark}`` maps and are not recorded.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass

from .children import Child
from .coordinator_final_marks import BakalariFinalMarksCoordinator
from .entity import BakalariEntity


def _average(value: Any) -> float | None:
    """Return the average rounded to two decimals, ``None`` when missing."""
    if value is None:
        return None
    try:
        return round(float(value), 2)
    except (TypeError, ValueError):
        return None


def _subject_index(term: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Return the subjects of a term keyed by stripped id.

    Some servers send subject ids with a leading space (``" 1"``), so the
    marks are joined on the stripped id.
    """
    index: dict[str, dict[str, Any]] = {}
    for subject in term.get("subjects") or []:
        if isinstance(subject, dict):
            index[str(subject.get("id") or "").strip()] = subject
    return index


def term_marks(term: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the marks of a term joined with their subjects, server order kept."""
    subjects = _subject_index(term)
    rows: list[dict[str, Any]] = []
    for mark in term.get("final_marks") or []:
        if not isinstance(mark, dict):
            continue
        subject_id = str(mark.get("subject_id") or "").strip()
        subject = subjects.get(subject_id) or {}
        rows.append(
            {
                "subject_id": subject_id,
                "abbrev": str(subject.get("abbrev") or ""),
                "name": str(subject.get("name") or ""),
                "mark": str(mark.get("mark_text") or ""),
            }
        )
    return rows


def compact_term(term: dict[str, Any]) -> dict[str, Any]:
    """Return the full attribute shape of one term (``latest`` / ``current``)."""
    return {
        "school_year": str(term.get("school_year") or ""),
        "semester": str(term.get("semester") or ""),
        "semester_name": str(term.get("semester_name") or ""),
        "label": str(term.get("label") or ""),
        "grade": term.get("grade"),
        "grade_name": str(term.get("grade_name") or ""),
        "year_in_school": term.get("year_in_school"),
        "closed": bool(term.get("closed")),
        "repeated": bool(term.get("repeated")),
        "achievement_text": str(term.get("achievement_text") or ""),
        "marks_average": _average(term.get("marks_average")),
        "absent_hours": term.get("absent_hours"),
        "not_excused_hours": term.get("not_excused_hours"),
        "certificate_date": term.get("certificate_date"),
        "marks": term_marks(term),
    }


def history_entry(term: dict[str, Any]) -> dict[str, Any]:
    """Return the trend row of one term (no marks)."""
    return {
        "school_year": str(term.get("school_year") or ""),
        "semester": str(term.get("semester") or ""),
        "label": str(term.get("label") or ""),
        "closed": bool(term.get("closed")),
        "marks_average": _average(term.get("marks_average")),
        "absent_hours": term.get("absent_hours"),
        "not_excused_hours": term.get("not_excused_hours"),
        "achievement_text": str(term.get("achievement_text") or ""),
    }


def term_entry(term: dict[str, Any]) -> dict[str, Any]:
    """Return the switchable row of one term with marks as ``{abbrev: mark}``."""
    marks: dict[str, str] = {}
    for row in term_marks(term):
        key = row["abbrev"] or row["name"] or row["subject_id"]
        marks[key] = row["mark"]
    return {
        "label": str(term.get("label") or ""),
        "school_year": str(term.get("school_year") or ""),
        "semester": str(term.get("semester") or ""),
        "closed": bool(term.get("closed")),
        "marks_average": _average(term.get("marks_average")),
        "marks": marks,
    }


def school_years(terms: list[dict[str, Any]]) -> list[str]:
    """Return the distinct school years in order of appearance (oldest first)."""
    years: list[str] = []
    for term in terms:
        year = str(term.get("school_year") or "")
        if year and year not in years:
            years.append(year)
    return years


class BakalariFinalMarksSensor(BakalariEntity, SensorEntity):
    """Vysvědčení of a child.

    State: average of the latest closed certificate term, unknown without one.
    """

    _attr_icon = "mdi:certificate"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 2
    _unrecorded_attributes = frozenset({"terms", "history"})

    def __init__(
        self, coordinator: BakalariFinalMarksCoordinator, child: Child
    ) -> None:
        """Initialize the sensor for a specific child."""
        super().__init__(coordinator, child)
        self.coordinator = coordinator
        self._attr_unique_id = f"{coordinator.entry.entry_id}:{child.key}:final_marks"
        self._attr_name = f"Vysvědčení - {child.short_name}"

    @property
    def native_value(self) -> float | None:
        """Return the average of the latest closed term."""
        latest = self.coordinator.latest_closed(self.child.key)
        if latest is None:
            return None
        return _average(latest.get("marks_average"))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the latest, current and historical terms for cards and templates."""
        terms = self.coordinator.select_terms(self.child.key)
        latest = self.coordinator.latest_closed(self.child.key)
        current = self.coordinator.current_open(self.child.key)
        return {
            "child_key": self.child.key,
            "terms_count": len(terms),
            "school_years": school_years(terms),
            "latest": compact_term(latest) if latest is not None else None,
            "current": compact_term(current) if current is not None else None,
            "history": [history_entry(term) for term in terms],
            "terms": [term_entry(term) for term in terms],
            "last_sync_ok": bool((self.coordinator.data or {}).get("last_sync_ok")),
        }
