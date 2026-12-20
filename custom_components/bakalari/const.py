"""Constants for the Bakalari integration."""

from datetime import timedelta
from typing import Final, NotRequired, Required, TypedDict

DOMAIN = "bakalari"

PLATFORMS = ["sensor", "binary_sensor", "calendar", "todo"]
MANUFACTURER = "Bakaláři pro HomeAssistant"
MODEL = "Bakaláři backend"

LIB_VERSION: Final = "1.10.0"
API_VERSION: Final = "0.13.0"
SW_VERSION: Final = f"API: {API_VERSION} Library: {LIB_VERSION}"
# Repair issue raised while more than one config entry exists.
ISSUE_MULTIPLE_CONFIG_ENTRIES: Final = "multiple_config_entries"
CONF_CHILDREN: Final = "children"
CONF_CREDENTIALS: Final = "credentials"
CONF_USER_ID: Final = "user_id"
CONF_USERNAME: Final = "username"
CONF_ACCESS_TOKEN: Final = "access_token"
CONF_REFRESH_TOKEN: Final = "refresh_token"
CONF_SERVER: Final = "server"
CONF_NAME: Final = "name"
CONF_SURNAME: Final = "surname"
CONF_SCHOOL: Final = "school"
CONF_HOMEWORKS_DAYS_BACK: Final = "homeworks_days_back"
HOMEWORKS_DEFAULT_DAYS_BACK: Final = 7
HOMEWORKS_MAX_DAYS_BACK: Final = 365
CONF_SCAN_INTERVAL: Final = "scan_interval"
CONF_SCHOOL_YEAR_START_DAY: Final = 1
CONF_SCHOOL_YEAR_START_MONTH: Final = 9
DEFAULT_SCAN_INTERVAL: Final = 900
# Interactive login in the flows; the user is waiting on the form.
LOGIN_TIMEOUT: Final = 30

# Module names as the school server reports them in ``/api/3/user``
# ``EnabledModules``. Entities of a module are created only for children whose
# school has the module enabled.
MODULE_MARKS: Final = "Marks"
MODULE_EVENTS: Final = "Events"
MODULE_SUBSTITUTIONS: Final = "Substitutions"
MODULE_SUBJECTS: Final = "Subjects"
MODULE_PAYMENTS: Final = "Payments"
MODULE_ACCESS_SYSTEM: Final = "AccessSystem"
RIGHT_STUDENT_AT_SCHOOL: Final = "CanShowStudentPresentAtSchool"


class ChildRecord(TypedDict, total=False):
    """Child record."""

    user_id: Required[str]
    username: Required[str]
    name: Required[str]
    surname: Required[str]
    school: Required[str]
    server: Required[str]
    access_token: NotRequired[str]
    refresh_token: NotRequired[str]


ChildrenMap = dict[str, ChildRecord]

SCHOOLS_CACHE_FILE: Final = "schools_cache.json"
# The school list changes rarely (schools moving to new servers); refresh it
# when a flow needs it and the stored copy is older than this.
SCHOOLS_CACHE_MAX_AGE: Final = timedelta(days=30)
# The list is built from hundreds of per-town requests, so allow a while.
SCHOOLS_FETCH_TIMEOUT: Final = 120
RATE_LIMIT_EXCEEDED: Final = "If the server returns a `Connection error`, you may have exceeded the request limit. Try again later or increase the polling interval."
