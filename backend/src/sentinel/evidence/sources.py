"""Where evidence comes from. Everything else in this package works with any `EvidenceSource`."""

import json
from datetime import datetime, timedelta
from typing import Any, NamedTuple, Protocol, cast

import httpx2
from pydantic import BaseModel, ValidationError

from sentinel.core.errors import EvidenceSourceError
from sentinel.evidence.catalogue import METRICS, Metric, Service, log_query

STEP_SECONDS = 15


class Period(NamedTuple):
    start: datetime
    end: datetime

    @property
    def minutes(self) -> float:
        return (self.end - self.start) / timedelta(minutes=1)


class Point(NamedTuple):
    at: datetime
    value: float


class EventCount(NamedTuple):
    level: str
    event: str
    lines: int


class LogLine(NamedTuple):
    at: datetime
    fields: dict[str, Any]


class EvidenceSource(Protocol):
    def metric(self, metric: Metric, period: Period) -> list[Point]:
        """Return the readings that exist, oldest first. Gaps are left out and never filled."""
        ...

    def event_counts(self, service: Service, period: Period) -> list[EventCount]:
        """Count log lines by level and event name."""
        ...

    def newest_lines(
        self, service: Service, level: str, event: str, period: Period, limit: int
    ) -> list[LogLine]:
        """Return the newest matching lines, oldest first."""
        ...


class LiveSource:
    """Reads Prometheus and Loki. Neither gives this code any way to change something."""

    def __init__(self, prometheus: httpx2.Client, loki: httpx2.Client) -> None:
        self._prometheus = prometheus
        self._loki = loki

    def metric(self, metric: Metric, period: Period) -> list[Point]:
        data = _fetch(
            self._prometheus,
            "/api/v1/query_range",
            _MetricReply,
            query=METRICS[metric].query,
            start=period.start.isoformat(),
            end=period.end.isoformat(),
            step=STEP_SECONDS,
        )
        # Every query in the catalogue adds its series together, so there is one or none.
        values = data.result[0].values if data.result else []
        points = [
            Point(datetime.fromtimestamp(at, period.end.tzinfo), float(v)) for at, v in values
        ]
        return [point for point in points if point.value == point.value]  # NaN means "unknown"

    def event_counts(self, service: Service, period: Period) -> list[EventCount]:
        seconds = round((period.end - period.start).total_seconds())
        data = _fetch(
            self._loki,
            "/loki/api/v1/query",
            _CountReply,
            # Loki does the counting. A traffic surge writes far too many lines to download.
            query=f"sum by (level, event) (count_over_time({log_query(service)} [{seconds}s]))",
            time=period.end.isoformat(),
        )
        return [
            EventCount(r.metric.get("level", ""), r.metric.get("event", ""), int(float(r.value[1])))
            for r in data.result
        ]

    def newest_lines(
        self, service: Service, level: str, event: str, period: Period, limit: int
    ) -> list[LogLine]:
        data = _fetch(
            self._loki,
            "/loki/api/v1/query_range",
            _LineReply,
            query=log_query(service, level, event),
            start=period.start.isoformat(),
            end=period.end.isoformat(),
            limit=limit,
            direction="backward",
        )
        lines = [
            LogLine(datetime.fromtimestamp(int(at) / 1e9, period.end.tzinfo), _parse(text))
            for stream in data.result
            for at, text in stream.values
        ]
        return sorted(lines, key=lambda line: line.at)


class _MetricSeries(BaseModel):
    values: list[tuple[float, str]]


class _MetricReply(BaseModel):
    result: list[_MetricSeries]


class _CountSeries(BaseModel):
    metric: dict[str, str]
    value: tuple[float, str]


class _CountReply(BaseModel):
    result: list[_CountSeries]


class _LineStream(BaseModel):
    values: list[tuple[str, str]]


class _LineReply(BaseModel):
    result: list[_LineStream]


def _fetch[Reply: BaseModel](
    client: httpx2.Client, path: str, reply: type[Reply], **params: str | int
) -> Reply:
    try:
        response = client.get(path, params=params).raise_for_status()
        return reply.model_validate(response.json()["data"])
    except (httpx2.HTTPError, ValidationError, ValueError, KeyError, TypeError) as error:
        # The cause is kept for our own logs. The message may be shown to a person.
        raise EvidenceSourceError(f"{client.base_url.host} did not give a usable reply.") from error


def _parse(text: str) -> dict[str, Any]:
    try:
        fields = json.loads(text)
    except (ValueError, RecursionError):  # not JSON, or nested without end
        fields = None
    return cast(dict[str, Any], fields) if isinstance(fields, dict) else {"line": text}
