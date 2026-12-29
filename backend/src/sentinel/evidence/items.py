"""One piece of evidence, as the model will read it and a person can check it."""

from datetime import datetime, timedelta
from enum import StrEnum
from typing import NamedTuple
from uuid import UUID

from sentinel.evidence.sources import Period

# Together with the middle half used in metrics.py, these still notice a fault that began 25
# minutes ago. Shorter periods miss it, because the fault itself starts to look usual.
RECENT = timedelta(minutes=10)
EARLIER = timedelta(minutes=60)


class EvidenceKind(StrEnum):
    METRIC = "metric"
    LOG = "log"
    RUNBOOK = "runbook"


def label(number: int) -> str:
    """Name a piece of evidence. It is short, because a model has to copy it exactly."""
    return f"E{number}"


class EvidenceItem(NamedTuple):
    kind: EvidenceKind
    source_ref: str  # the query and times, so that a person can run it again
    content: str
    unusual: bool = False  # a change or an error, decided by rules and not by a model
    chunk_id: UUID | None = None  # the runbook section that this quotes

    @property
    def headline(self) -> str:
        return self.content.partition("\n")[0]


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


def ago(at: datetime, now: datetime) -> str:
    """How long ago something was. A model compares two clock times less reliably than a person."""
    seconds = round((now - at) / timedelta(seconds=1))
    if seconds >= 120:
        return f"{round(seconds / 60)} minutes ago"
    return "1 second ago" if seconds == 1 else f"{seconds} seconds ago"


def describe(period: Period) -> str:
    return f"{clock(period.start)} to {clock(period.end)}"
