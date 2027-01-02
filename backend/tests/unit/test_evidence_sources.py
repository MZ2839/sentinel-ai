from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import httpx2
import pytest

from sentinel.core.errors import EvidenceSourceError
from sentinel.evidence.catalogue import METRICS, Metric, Service, log_query
from sentinel.evidence.sources import EventCount, LiveSource, Period

END = datetime(2026, 12, 27, 10, 0, tzinfo=UTC)
PERIOD = Period(END - timedelta(minutes=5), END)
AT = END.timestamp()


def source(reply: Callable[[httpx2.Request], httpx2.Response]) -> LiveSource:
    client = httpx2.Client(base_url="http://telemetry", transport=httpx2.MockTransport(reply))
    return LiveSource(client, client)


def replying(result: object) -> LiveSource:
    return source(lambda _: httpx2.Response(200, json={"data": {"result": result}}))


def test_every_metric_has_a_definition() -> None:
    assert set(METRICS) == set(Metric)


def test_unknown_readings_are_left_out_and_not_turned_into_zero() -> None:
    points = replying([{"values": [[AT - 30, "2"], [AT - 15, "NaN"], [AT, "0"]]}]).metric(
        Metric.QUEUE_LENGTH, PERIOD
    )
    assert [(p.at, p.value) for p in points] == [(END - timedelta(seconds=30), 2), (END, 0)]


def test_no_series_means_no_readings() -> None:
    assert replying([]).metric(Metric.EMAIL_RATE, PERIOD) == []


def test_loki_counts_the_lines() -> None:
    queries: list[str] = []

    def reply(request: httpx2.Request) -> httpx2.Response:
        queries.append(request.url.params["query"])
        rows = [{"metric": {"level": "info", "event": "heartbeat"}, "value": [AT, "20"]}]
        return httpx2.Response(200, json={"data": {"result": rows}})

    counts = source(reply).event_counts(Service.NOTIFIER_WORKER, PERIOD)
    assert counts == [EventCount("info", "heartbeat", 20)]
    assert "count_over_time" in queries[0]
    assert "[300s]" in queries[0]


def test_lines_are_sorted_and_plain_text_is_kept() -> None:
    ns = int(AT) * 10**9
    streams = [
        {"values": [[str(ns), '{"event": "late"}'], [str(ns - 2 * 10**9), "not json"]]},
        {"values": [[str(ns - 10**9), "[1, 2]"]]},
    ]
    lines = replying(streams).newest_lines(Service.PARCELS_API, "info", "x", PERIOD, 20)
    assert [line.fields for line in lines] == [
        {"line": "not json"},
        {"line": "[1, 2]"},
        {"event": "late"},
    ]


@pytest.mark.parametrize("depth", [500, 5_000, 200_000])
def test_a_line_that_is_nested_too_deeply_does_not_stop_the_investigation(depth: int) -> None:
    text = '{"a": ' * depth + "1" + "}" * depth
    streams = [{"values": [[str(int(AT) * 10**9), text]]}]
    [line] = replying(streams).newest_lines(Service.PARCELS_API, "info", "x", PERIOD, 20)
    assert str(line.fields)


def test_text_from_logs_cannot_change_the_query() -> None:
    query = log_query(Service.PARCELS_API, "info", 'x" or service="secret')
    assert query.endswith(r'event="x\" or service=\"secret"')


@pytest.mark.parametrize(
    "reply",
    [
        httpx2.Response(500),
        httpx2.Response(200, text="<html>"),
        httpx2.Response(200, json=[]),
        httpx2.Response(200, json={"data": {"result": [{"values": "?"}]}}),
    ],
)
def test_a_bad_reply_is_an_error_and_not_an_empty_result(reply: httpx2.Response) -> None:
    with pytest.raises(EvidenceSourceError):
        source(lambda _: reply).metric(Metric.API_UP, PERIOD)


def test_a_timeout_is_an_error() -> None:
    def fail(_: httpx2.Request) -> httpx2.Response:
        raise httpx2.ReadTimeout("slow")

    with pytest.raises(EvidenceSourceError, match="telemetry"):
        source(fail).event_counts(Service.PARCELS_API, PERIOD)
