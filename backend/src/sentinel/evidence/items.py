"""One piece of evidence, as the model will read it and a person can check it."""

from datetime import datetime, timedelta
from enum import StrEnum
from typing import NamedTuple

from sentinel.evidence.sources import Period

RECENT = timedelta(minutes=5)
EARLIER = timedelta(minutes=20)


class EvidenceKind(StrEnum):
    METRIC = "metric"
    LOG = "log"


class EvidenceItem(NamedTuple):
    kind: EvidenceKind
    source_ref: str  # the query and times, so that a person can run it again
    content: str


class Window(NamedTuple):
    """The last few minutes, and the time just before them to compare with."""

    recent: Period
    earlier: Period

    @classmethod
    def ending(cls, end: datetime) -> "Window":
        start = end - RECENT
        return cls(Period(start, end), Period(start - EARLIER, start))


def clock(at: datetime) -> str:
    return at.strftime("%H:%M:%S")


def describe(period: Period) -> str:
    return f"{clock(period.start)} to {clock(period.end)}"
