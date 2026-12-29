"""Compares a metric with its own recent past and describes the result in a few lines."""

from collections.abc import Callable
from datetime import datetime, timedelta
from enum import StrEnum
from itertools import takewhile
from statistics import fmean, median, quantiles
from typing import NamedTuple

from sentinel.evidence.catalogue import METRICS, Metric
from sentinel.evidence.items import EvidenceItem, EvidenceKind, Window, clock, describe
from sentinel.evidence.sources import STEP_SECONDS, EvidenceSource, Period, Point

NOW = timedelta(minutes=1)
# Two readings missed in a row. Without this, one reading from just before a metric stopped would
# be averaged alone and could look usual.
STOPPED = timedelta(seconds=2 * STEP_SECONDS)
# Two minutes of readings. With fewer, "usual" would be a guess.
MIN_EARLIER_POINTS = 8
# This many usual readings in a row mean that an earlier problem had ended.
RECOVERED_POINTS = 2


class Verdict(StrEnum):
    USUAL = "usual"
    HIGHER = "higher than usual"
    LOWER = "lower than usual"
    MISSING = "no longer reported"
    UNKNOWN = "cannot be compared"


class UsualRange(NamedTuple):
    middle: float
    low: float
    high: float


class MetricSummary(NamedTuple):
    verdict: Verdict
    now: float | None
    usual: UsualRange | None
    changed_at: datetime | None
    # Set when the newest readings are usual again. The verdict changes after a whole minute.
    back_since: datetime | None = None


def summarise(
    recent: list[Point], earlier: list[Point], end: datetime, min_change: float
) -> MetricSummary:
    latest = [point.value for point in recent if point.at > end - NOW]
    still_reported = any(point.at > end - STOPPED for point in recent)
    now = fmean(latest) if still_reported else None
    usual = _usual_range([point.value for point in earlier])

    if now is None:
        # Something that was reported and has stopped is a finding. Something never seen is not.
        last = max((point.at for point in [*earlier, *recent]), default=None)
        return MetricSummary(Verdict.MISSING if last else Verdict.UNKNOWN, None, usual, last)
    if usual is None:
        return MetricSummary(Verdict.UNKNOWN, now, None, None)

    margin = max(min_change, abs(usual.middle) / 4)
    low, high = usual.low - margin, usual.high + margin
    if low <= now <= high:
        return MetricSummary(Verdict.USUAL, now, usual, None)
    back = list(takewhile(lambda point: low <= point.value <= high, reversed(recent)))
    back_since = back[-1].at if len(back) >= RECOVERED_POINTS else None
    if now > high:
        began = _began(recent, lambda v: v > high)
        return MetricSummary(Verdict.HIGHER, now, usual, began, back_since)
    return MetricSummary(Verdict.LOWER, now, usual, _began(recent, lambda v: v < low), back_since)


def _began(recent: list[Point], unusual: Callable[[float], bool]) -> datetime | None:
    """When the present change began, and not some brief one before it that recovered."""
    began: datetime | None = None
    usual_in_a_row = 0
    for point in reversed(recent):
        if unusual(point.value):
            began, usual_in_a_row = point.at, 0
        elif began:
            usual_in_a_row += 1
            if usual_in_a_row == RECOVERED_POINTS:
                break
    return began


def _usual_range(values: list[float]) -> UsualRange | None:
    """The middle half of earlier readings, so that the start of a fault does not count as usual."""
    if len(values) < MIN_EARLIER_POINTS:
        return None
    quarters = quantiles(values, n=4, method="inclusive")
    return UsualRange(median(values), quarters[0], quarters[-1])


def collect_metric(source: EvidenceSource, metric: Metric, window: Window) -> EvidenceItem:
    definition = METRICS[metric]
    recent = source.metric(metric, window.recent)
    earlier = source.metric(metric, window.earlier)
    summary = summarise(recent, earlier, window.recent.end, definition.min_change)

    now = "no reading" if summary.now is None else _number(summary.now)
    lines = [f"{definition.title}.", f"Average over the last minute: {now}."]
    if summary.usual:
        middle, low, high = map(_number, summary.usual)
        lines.append(f"Usual: {middle}, typically {low} to {high} ({describe(window.earlier)}).")
    else:
        lines.append("Usual: not known, because there is too little earlier data.")
    lines.append(f"Compared with usual: {summary.verdict}.")
    if summary.changed_at:
        event = "Unusual since"
        if summary.verdict is Verdict.MISSING:
            event = "Last reading"
        elif summary.changed_at == recent[0].at:
            event = "Already unusual at"  # it began before the readings shown here
        lines.append(f"{event}: {clock(summary.changed_at)} UTC.")
    if summary.back_since:
        lines.append(f"Back to usual since {clock(summary.back_since)} UTC, for under a minute.")
    lines.append(f"One reading a minute: {_readings(recent, window.recent)}.")

    reference = f"Prometheus: {definition.query} ({describe(window.recent)} UTC)"
    unusual = summary.verdict not in {Verdict.USUAL, Verdict.UNKNOWN}
    return EvidenceItem(EvidenceKind.METRIC, reference, "\n".join(lines), unusual)


def _readings(points: list[Point], period: Period) -> str:
    """The last reading in each minute, so that the shape can be seen without every number."""
    readings: list[str] = []
    end = period.start + NOW
    while end <= period.end:
        value = next((p.value for p in reversed(points) if end - NOW < p.at <= end), None)
        readings.append("none" if value is None else _number(value))
        end += NOW
    return ", ".join(readings)


def _number(value: float) -> str:
    return f"{value:,.0f}" if abs(value) >= 100 else f"{value:.3g}"
