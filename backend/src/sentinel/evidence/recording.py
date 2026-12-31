"""Saves what a source answered, and gives the same answers again later.

A recording gives every run the same evidence, needs nothing running and cannot be affected by
one run changing what the next one sees. Its limit is that it only knows what was asked at the
time. Anything else is answered with "no data" and counted in `misses`, so that it is not hidden.
"""

from datetime import datetime

from pydantic import BaseModel

from sentinel.evidence.catalogue import Metric, Service
from sentinel.evidence.sources import EventCount, EvidenceSource, LogLine, Period, Point


class Recording(BaseModel):
    note: str = "Recorded from the simulated company. None of this data is real."
    ended_at: datetime
    points: dict[str, list[Point]] = {}
    counts: dict[str, list[EventCount]] = {}
    lines: dict[str, list[LogLine]] = {}

    @property
    def metrics(self) -> list[Metric]:
        """Those in the catalogue at the time. "No data" for a newer one would be misleading."""
        asked = {key.rsplit(" | ", 1)[-1] for key in self.points}
        return [metric for metric in Metric if metric in asked]


class Recorder:
    """Passes each question on to another source, and keeps the answer."""

    def __init__(self, source: EvidenceSource, ended_at: datetime) -> None:
        self._source = source
        self.recording = Recording(ended_at=ended_at)

    def metric(self, metric: Metric, period: Period) -> list[Point]:
        answer = self._source.metric(metric, period)
        self.recording.points[_key(period, metric)] = answer
        return answer

    def event_counts(self, service: Service, period: Period) -> list[EventCount]:
        answer = self._source.event_counts(service, period)
        self.recording.counts[_key(period, service)] = answer
        return answer

    def newest_lines(
        self, service: Service, level: str, event: str, period: Period, limit: int
    ) -> list[LogLine]:
        answer = self._source.newest_lines(service, level, event, period, limit)
        self.recording.lines[_key(period, service, level, event, limit)] = answer
        return answer


class RecordedSource:
    def __init__(self, recording: Recording) -> None:
        self._recording = recording
        self.misses: list[str] = []

    def metric(self, metric: Metric, period: Period) -> list[Point]:
        return self._find(self._recording.points, _key(period, metric))

    def event_counts(self, service: Service, period: Period) -> list[EventCount]:
        return self._find(self._recording.counts, _key(period, service))

    def newest_lines(
        self, service: Service, level: str, event: str, period: Period, limit: int
    ) -> list[LogLine]:
        return self._find(self._recording.lines, _key(period, service, level, event, limit))

    def _find[T](self, answers: dict[str, list[T]], key: str) -> list[T]:
        if key not in answers:
            self.misses.append(key)
        return answers.get(key, [])


def _key(period: Period, *question: str | int) -> str:
    return " | ".join([period.start.isoformat(), period.end.isoformat(), *map(str, question)])
