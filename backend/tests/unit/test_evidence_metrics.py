from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from sentinel.evidence.catalogue import Metric
from sentinel.evidence.items import Window
from sentinel.evidence.metrics import Verdict, collect_metric, summarise
from sentinel.evidence.recording import RecordedSource, Recording
from sentinel.evidence.sources import Period, Point

END = datetime(2026, 12, 27, 10, 0, tzinfo=UTC)
STEP = timedelta(seconds=15)


def readings(*values: float, end: datetime = END) -> list[Point]:
    return [Point(end - STEP * (len(values) - 1 - i), value) for i, value in enumerate(values)]


EARLIER = readings(*[1.8, 2.0, 2.2, 1.9, 2.1] * 4, end=END - timedelta(minutes=5))


@pytest.mark.parametrize(
    ("recent", "verdict"),
    [
        ([2.0] * 20, Verdict.USUAL),
        ([2.0] * 10 + [0.0] * 10, Verdict.LOWER),
        ([2.0] * 10 + [20.0] * 10, Verdict.HIGHER),
        ([2.4] * 20, Verdict.USUAL),  # outside the earlier range, but by too little to matter
        ([0.0] * 10 + [2.0] * 10, Verdict.USUAL),  # it has already recovered
    ],
)
def test_the_last_minute_is_compared_with_what_was_usual(
    recent: list[float], verdict: Verdict
) -> None:
    assert summarise(readings(*recent), EARLIER, END, min_change=0.5).verdict is verdict


@pytest.mark.parametrize(
    ("recent", "readings_ago"),
    [
        ([2.0] * 10 + [0.0] * 10, 9),
        ([2.0] * 4 + [0.0] + [2.0] * 10 + [0.0] * 5, 4),  # a brief dip that recovered is not it
        ([2.0] * 10 + [0.0] * 4 + [2.0] + [0.0] * 5, 9),  # one usual reading does not end it
        ([2.0] * 10 + [20.0] * 5 + [0.0] * 5, 4),  # a rise is not the start of a fall
        ([2.0] * 10 + [0.0] * 8 + [2.0] * 2, 9),  # recovering, but not for a whole minute yet
    ],
)
def test_it_says_when_the_change_began(recent: list[float], readings_ago: int) -> None:
    summary = summarise(readings(*recent), EARLIER, END, 0.5)
    assert summary.verdict is Verdict.LOWER
    assert summary.changed_at == END - STEP * readings_ago


@pytest.mark.parametrize(
    ("recent", "back"),
    [
        ([2.0] * 10 + [0.0] * 10, None),
        ([2.0] * 10 + [0.0] * 9 + [2.0], None),  # one reading may be chance
        ([2.0] * 10 + [0.0] * 8 + [2.0] * 2, 1),
        ([2.0] * 10 + [0.0] * 6 + [2.0] * 2 + [0.0] * 2, None),  # it came back
    ],
)
def test_it_says_when_a_metric_is_recovering(recent: list[float], back: int | None) -> None:
    summary = summarise(readings(*recent), EARLIER, END, 0.5)
    assert summary.verdict is Verdict.LOWER  # not over until it has been usual for a minute
    assert summary.back_since == (None if back is None else END - STEP * back)


def test_a_recovering_metric_says_so_and_stays_unusual() -> None:
    path = Path(__file__).parents[3] / "evals/recordings/dev-09.json"
    recording = Recording.model_validate_json(path.read_text())
    source, window = RecordedSource(recording), Window.ending(recording.ended_at)
    queue = collect_metric(source, Metric.QUEUE_LENGTH, window)
    assert "Back to usual since 07:07:20 UTC, for under a minute." in queue.content
    assert queue.unusual
    bookings = collect_metric(source, Metric.BOOKING_RATE, window)
    assert "Back to usual" not in bookings.content


def test_a_metric_that_stops_is_a_finding_and_not_a_zero() -> None:
    before_it_stopped = readings(2.0, 2.0, end=END - timedelta(minutes=2))
    summary = summarise(before_it_stopped, EARLIER, END, 0.5)
    assert (summary.verdict, summary.now) == (Verdict.MISSING, None)
    assert summary.changed_at == END - timedelta(minutes=2)


@pytest.mark.parametrize(
    ("seconds_ago", "verdict"),
    [(0, Verdict.USUAL), (15, Verdict.USUAL), (30, Verdict.MISSING), (45, Verdict.MISSING)],
)
def test_one_old_reading_does_not_stand_for_the_last_minute(
    seconds_ago: int, verdict: Verdict
) -> None:
    recent = readings(*[2.0] * 20, end=END - timedelta(seconds=seconds_ago))
    assert summarise(recent, EARLIER, END, 0.5).verdict is verdict


@pytest.mark.parametrize("recent", [[], readings(5.0)])
def test_without_enough_history_nothing_is_claimed(recent: list[Point]) -> None:
    summary = summarise(recent, [], END, 0.5)
    assert (summary.verdict, summary.usual, summary.changed_at) == (Verdict.UNKNOWN, None, None)


@pytest.mark.parametrize(
    ("minutes_ago", "verdict"),
    [(1, Verdict.LOWER), (10, Verdict.LOWER), (24, Verdict.LOWER), (40, Verdict.USUAL)],
)
def test_how_old_a_fault_can_be(minutes_ago: int, verdict: Verdict) -> None:
    """The last case records a known limit: by then the fault looks usual."""
    window = Window.ending(END)
    began = END - timedelta(minutes=minutes_ago)

    def values(period: Period) -> list[Point]:
        times = [period.start + STEP * n for n in range(1, int(period.minutes * 4) + 1)]
        return [Point(at, 0.0 if at > began else 1.9 + 0.2 * (i % 2)) for i, at in enumerate(times)]

    summary = summarise(values(window.recent), values(window.earlier), END, 0.5)
    assert summary.verdict is verdict


def test_a_brief_earlier_problem_does_not_become_usual() -> None:
    earlier = readings(*[2.0] * 76, *[500.0] * 4, end=END - timedelta(minutes=5))
    summary = summarise(readings(*[100.0] * 20), earlier, END, 10)
    assert summary.verdict is Verdict.HIGHER
