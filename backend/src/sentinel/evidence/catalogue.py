"""Everything that may be read, by name.

The model will choose from these names and never write a query. A query from a model would be
untrusted input running against the monitoring systems, and a wrong one is hard to notice.
"""

import json
from collections.abc import Mapping
from enum import StrEnum
from typing import NamedTuple


class Service(StrEnum):
    """Services whose logs are collected. The database and Redis do not send theirs to Loki."""

    PARCELS_API = "parcels-api"
    NOTIFIER_WORKER = "notifier-worker"


class Metric(StrEnum):
    API_UP = "api_up"
    WORKER_UP = "worker_up"
    BOOKING_RATE = "booking_rate"
    EMAIL_RATE = "email_rate"
    QUEUE_LENGTH = "queue_length"
    EMAIL_DELAY = "email_delay"
    API_ERROR_SHARE = "api_error_share"
    API_RESPONSE_TIME = "api_response_time"
    DATABASE_CONNECTIONS = "database_connections"
    ADDRESS_LOOKUP_TIME = "address_lookup_time"


class MetricDefinition(NamedTuple):
    title: str
    query: str
    # Changes smaller than this are ignored, however unusual. It is in the metric's own unit.
    min_change: float


METRICS: Mapping[Metric, MetricDefinition] = {
    Metric.API_UP: MetricDefinition(
        "Bookings API reachable (1 is yes, 0 is no)", 'up{service="parcels-api"}', 0.1
    ),
    Metric.WORKER_UP: MetricDefinition(
        "Notification worker reachable (1 is yes, 0 is no)", 'up{service="notifier-worker"}', 0.1
    ),
    Metric.BOOKING_RATE: MetricDefinition(
        "Parcels booked per second", "sum(rate(parcels_booked_total[30s]))", 0.5
    ),
    Metric.EMAIL_RATE: MetricDefinition(
        "Notification emails sent per second", "sum(rate(notifications_sent_total[30s]))", 0.5
    ),
    Metric.QUEUE_LENGTH: MetricDefinition(
        "Notifications waiting in the queue", "sum(notification_queue_depth)", 10
    ),
    Metric.EMAIL_DELAY: MetricDefinition(
        "Seconds from booking to email, for the slowest 5% of emails sent",
        "histogram_quantile(0.95, sum by (le) (rate(notification_delay_seconds_bucket[1m])))",
        2,
    ),
    # Dividing by all requests gives no answer when there are none. "or vector(0)" around the
    # whole expression would instead claim that a dead API has no errors.
    Metric.API_ERROR_SHARE: MetricDefinition(
        "Share of API requests that failed with a server error (0 to 1)",
        '(sum(rate(http_requests_total{status=~"5.."}[1m])) or vector(0))'
        " / sum(rate(http_requests_total[1m]))",
        0.02,
    ),
    Metric.API_RESPONSE_TIME: MetricDefinition(
        "API response time in seconds, for the slowest 5% of requests",
        "histogram_quantile(0.95, sum by (le) (rate(http_request_duration_seconds_bucket[1m])))",
        0.1,
    ),
    Metric.DATABASE_CONNECTIONS: MetricDefinition(
        "Share of the API's database connections that are in use (0 to 1)",
        "sum(database_connections_in_use) / sum(database_connections_limit)",
        0.3,
    ),
    # Another company runs this service, so all that can be seen is how long the API waited for it.
    Metric.ADDRESS_LOOKUP_TIME: MetricDefinition(
        "Seconds that the API waited for the address service, for the slowest 5% of lookups",
        "histogram_quantile(0.95, sum by (le) (rate(address_lookup_seconds_bucket[1m])))",
        0.1,
    ),
}


def log_query(service: Service, level: str | None = None, event: str | None = None) -> str:
    """Build a Loki query. Levels and events come from log lines, so they are untrusted text."""
    labels = f"service={_quote(service)}"
    if level is not None:
        labels += f", level={_quote(level)}"
    # Dropping the error keeps lines that are not JSON. They count as having no event name.
    query = f'{{{labels}}} | json event="event" | drop __error__, __error_details__'
    if event is not None:
        query += f" | event={_quote(event)}"
    return query


def _quote(text: str) -> str:
    return json.dumps(text, ensure_ascii=False)
