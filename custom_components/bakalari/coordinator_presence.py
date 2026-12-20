"""Presence coordinator: is the student at school right now (access system).

Only children whose school enables the ``AccessSystem`` module with the right
``CanShowStudentPresentAtSchool`` are polled.  The coordinator is created only
when at least one child qualifies.
"""

from __future__ import annotations

import logging
from typing import Any

from .api import BakalariClient
from .const import MODULE_ACCESS_SYSTEM, RIGHT_STUDENT_AT_SCHOOL
from .coordinator_base import BakalariChildSnapshotCoordinator

_LOGGER = logging.getLogger(__name__)

CONF_SCAN_INTERVAL_PRESENCE = "scan_interval_presence"
PRESENCE_DEFAULT_SCAN_INTERVAL = 600


class BakalariPresenceCoordinator(BakalariChildSnapshotCoordinator):
    """Coordinator polling ``/api/3/user/student-at-school`` per eligible child.

    ``data["at_school_by_child"]`` maps ``child_key`` to ``True`` / ``False``.
    """

    module_name = "presence"
    required_module = MODULE_ACCESS_SYSTEM
    require_module_confirmation = True
    data_key = "at_school_by_child"
    conf_scan_interval = CONF_SCAN_INTERVAL_PRESENCE
    default_scan_interval = PRESENCE_DEFAULT_SCAN_INTERVAL

    def is_enabled(self, child_key: str) -> bool:
        """Require the access system module together with the presence right."""
        if self._user is None:
            return False
        return bool(
            self._user.has_right(
                child_key, MODULE_ACCESS_SYSTEM, RIGHT_STUDENT_AT_SCHOOL
            )
        )

    async def _fetch_child(self, client: BakalariClient) -> bool | None:
        """Return the presence flag of one child."""
        return await client.async_get_student_at_school()

    def select_at_school(self, child_key: str | None) -> bool | None:
        """Return the cached presence flag of a child."""
        value: Any = self.select(child_key)
        return value if isinstance(value, bool) else None
