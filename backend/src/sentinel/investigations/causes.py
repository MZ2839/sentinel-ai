"""The causes that a diagnosis may name.

A fixed list means that code can check and score an answer exactly. It also makes the task easier
than explaining a fault from nothing, which has to be said wherever results are reported.

Each meaning says what the cause is and never how it looks, or the diagnosis would only be a
lookup. Most of these faults do not exist in the simulated company.
"""

from collections.abc import Mapping
from enum import StrEnum


class Cause(StrEnum):
    API_STOPPED = "api_stopped"
    BAD_CONFIGURATION = "bad_configuration"
    BAD_RELEASE = "bad_release"
    CERTIFICATE_EXPIRED = "certificate_expired"
    DATABASE_CONNECTIONS_EXHAUSTED = "database_connections_exhausted"
    DATABASE_DISK_FULL = "database_disk_full"
    DATABASE_QUERY_SLOW = "database_query_slow"
    DATABASE_UNAVAILABLE = "database_unavailable"
    DEPENDENCY_TIMEOUT = "dependency_timeout"
    MAIL_LOGIN_REFUSED = "mail_login_refused"
    MAIL_PROVIDER_DOWN = "mail_provider_down"
    MALFORMED_MESSAGE = "malformed_message"
    MESSAGES_LOST = "messages_lost"
    NETWORK_FAULT = "network_fault"
    QUEUE_FULL = "queue_full"
    QUEUE_UNAVAILABLE = "queue_unavailable"
    TRAFFIC_SURGE = "traffic_surge"
    WORKER_OUT_OF_MEMORY = "worker_out_of_memory"
    WORKER_PAUSED = "worker_paused"
    WORKER_SLOW = "worker_slow"
    WORKER_STOPPED = "worker_stopped"
    UNKNOWN = "unknown"


MEANINGS: Mapping[Cause, str] = {
    Cause.API_STOPPED: "The bookings API is not running.",
    Cause.BAD_CONFIGURATION: "A wrong setting was deployed.",
    Cause.BAD_RELEASE: "A new version of a service has a bug.",
    Cause.CERTIFICATE_EXPIRED: "A security certificate is out of date.",
    Cause.DATABASE_CONNECTIONS_EXHAUSTED: "Every database connection is in use.",
    Cause.DATABASE_DISK_FULL: "The database has no disk space left.",
    Cause.DATABASE_QUERY_SLOW: "One kind of database query takes far too long.",
    Cause.DATABASE_UNAVAILABLE: "The database is not running or cannot be reached.",
    Cause.DEPENDENCY_TIMEOUT: "Another company's service that the API calls is too slow.",
    Cause.MAIL_LOGIN_REFUSED: "The mail provider does not accept our login.",
    Cause.MAIL_PROVIDER_DOWN: "The mail provider is not working.",
    Cause.MALFORMED_MESSAGE: "One message in the queue has bad contents and cannot be handled.",
    Cause.MESSAGES_LOST: "Messages left the queue and their emails were never sent.",
    Cause.NETWORK_FAULT: "Two services cannot reach each other.",
    Cause.QUEUE_FULL: "Redis has no memory left for new messages.",
    Cause.QUEUE_UNAVAILABLE: "Redis is not running or cannot be reached.",
    Cause.TRAFFIC_SURGE: "Bookings arrive faster than a healthy system can handle.",
    Cause.WORKER_OUT_OF_MEMORY: "The notification worker uses too much memory and is stopped.",
    Cause.WORKER_PAUSED: "The notification worker was told to leave the queue alone.",
    Cause.WORKER_SLOW: "The notification worker takes far too long over each email.",
    Cause.WORKER_STOPPED: "The notification worker is not running, and nothing restarts it.",
    Cause.UNKNOWN: "None of these fits, or the evidence is not enough to choose.",
}
