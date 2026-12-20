"""Sensor platform for Bakalari - zprávy dítěte."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator_absence import BakalariAbsenceCoordinator
from .coordinator_base import BakalariChildSnapshotCoordinator
from .coordinator_homeworks import BakalariHomeworksCoordinator
from .coordinator_marks import BakalariMarksCoordinator
from .coordinator_messages import BakalariMessagesCoordinator
from .coordinator_noticeboard import BakalariNoticeboardCoordinator
from .coordinator_timetable import BakalariTimetableCoordinator
from .sensor_absence import BakalariAbsenceSensor
from .sensor_events import BakalariEventsSensor
from .sensor_final_marks import BakalariFinalMarksSensor
from .sensor_helpers import (
    build_subjects_listener,
    get_child_subjects,
    seed_created_subjects_from_data,
)
from .sensor_homeworks import BakalariHomeworksSensor
from .sensor_marks import (
    BakalariIndexHelperSensor,
    BakalariLastMarkSensor,
    BakalariNewMarksSensor,
    BakalariSubjectMarksSensor,
)
from .sensor_measures import BakalariMeasuresSensor
from .sensor_messages import BakalariMessagesSensor
from .sensor_noticeboard import BakalariNoticeboardSensor
from .sensor_payments import BakalariPaymentsSensor
from .sensor_subjects import BakalariSubjectsSensor
from .sensor_substitutions import BakalariSubstitutionsSensor
from .sensor_timetable import BakalariTimetableSensor
from .sensor_user import BakalariUserSensor

_LOGGER = logging.getLogger(__name__)

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: config_entries.ConfigEntry,
    async_add_entities: AddEntitiesCallback,
):
    """Set up Bakalari sensors from a config entry."""
    data = hass.data.get(DOMAIN, {}).get(entry.entry_id, {})
    children = data["children"].children
    coord_marks: BakalariMarksCoordinator = data.get("marks")
    coord_msgs: BakalariMessagesCoordinator = data.get("messages")
    coord_tt: BakalariTimetableCoordinator = data.get("timetable")
    coord_noticeb: BakalariNoticeboardCoordinator = data.get("noticeboard")
    coord_absence: BakalariAbsenceCoordinator = data.get("absence")
    coord_homeworks: BakalariHomeworksCoordinator = data.get("homeworks")
    coord_user = data.get("user")

    # Snapshot coordinators added in 1.10: (runtime key, sensor class). A sensor
    # is created only for children whose school enables the module.
    module_sensors: list[tuple[BakalariChildSnapshotCoordinator, type]] = [
        (coord, cls)
        for key, cls in (
            ("substitutions", BakalariSubstitutionsSensor),
            ("events", BakalariEventsSensor),
            ("subjects", BakalariSubjectsSensor),
            ("measures", BakalariMeasuresSensor),
            ("final_marks", BakalariFinalMarksSensor),
            ("payments", BakalariPaymentsSensor),
        )
        if (coord := data.get(key)) is not None
    ]

    entities = []
    data_now = coord_marks.data or {}

    # Create sensors for children.
    for child in children:
        # Base senors
        _LOGGER.debug(
            "[class=%s module=%s] Creating base sensors for child %s",
            async_setup_entry.__qualname__,
            __name__,
            child,
        )
        if coord_marks is not None:
            entities.append(BakalariNewMarksSensor(coord_marks, child))
            entities.append(BakalariLastMarkSensor(coord_marks, child))
            entities.append(BakalariIndexHelperSensor(coord_marks, child))
        if coord_msgs is not None:
            entities.append(BakalariMessagesSensor(coord_msgs, child))
        if coord_tt is not None:
            entities.append(BakalariTimetableSensor(coord_tt, child))
        if coord_noticeb is not None:
            entities.append(BakalariNoticeboardSensor(coord_noticeb, child))
        if coord_absence is not None:
            entities.append(BakalariAbsenceSensor(coord_absence, child))
        if coord_homeworks is not None:
            entities.append(BakalariHomeworksSensor(coord_homeworks, child))
        if coord_user is not None:
            entities.append(BakalariUserSensor(coord_user, child))
        entities.extend(
            cls(coord, child)
            for coord, cls in module_sensors
            if coord.is_enabled(child.key)
        )

        # Per-subject sensors
        subjects_dict: dict[str, Any] = get_child_subjects(coord_marks, child)
        _LOGGER.debug(
            "[class=%s module=%s] Setting up subjects for child: %s: %s",
            async_setup_entry.__qualname__,
            __name__,
            child,
            subjects_dict.get("friendly_names", {}),
        )

        subjects: dict[str, dict[str, Any]] = subjects_dict.get("mapping_names", {})
        subj_sensors: list[dict[str, str]] = [
            {"id": s_id, "abbr": s_data["abbr"]} for s_id, s_data in subjects.items()
        ]

        entities.extend(
            BakalariSubjectMarksSensor(
                coord_marks, child, subject_sensor["id"], subject_sensor["abbr"]
            )
            for subject_sensor in subj_sensors
        )

    async_add_entities(entities, update_before_add=True)

    # Dynamic per-subject sensors (no reload required)
    created_subjects = seed_created_subjects_from_data(coord_marks, data_now)
    coord_marks.async_add_listener(
        build_subjects_listener(coord_marks, created_subjects, async_add_entities)
    )
