"""Reduces a service's logs to one short item for each kind of line."""

from collections.abc import Sequence
from enum import StrEnum
from typing import Any, NamedTuple

from sentinel.core.db import storable
from sentinel.evidence.catalogue import Service, log_query
from sentinel.evidence.items import (
    EARLIER,
    RECENT,
    EvidenceItem,
    EvidenceKind,
    Window,
    clock,
    describe,
)
from sentinel.evidence.sources import EvidenceSource, LogLine, Period
from sentinel.llm.redaction import redact

MAX_KINDS = 10
LINES_READ = 20
EXAMPLES = 2
MAX_VALUE_LENGTH = 240
MAX_DETAILS_LENGTH = 600  # one line with a thousand fields must not fill the whole question
# When three lines were to be expected, seeing none by chance happens about once in twenty times.
MIN_EXPECTED = 3
# A line that is expected less than once in the recent period is rare, so seeing it means something.
RARE = 1
_LEVELS = ("critical", "error", "warning", "info", "debug")
_FAILURES = {"critical", "error"}
_NOT_DETAILS = {"event", "level", "timestamp"}


class Change(StrEnum):
    NEW = "This kind of line is new."
    STOPPED = "These lines have stopped."
    PAST = "This happened earlier and has not happened since."
    RARE = "This kind of line is rare. It also appeared earlier."
    CONTINUING = "These lines also appeared earlier."
    UNKNOWN = "There are no earlier logs to compare with."


class LineKind(NamedTuple):
    level: str
    event: str
    recent: int
    earlier: int | None  # None when the service has no earlier logs at all

    @property
    def change(self) -> Change:
        if self.earlier is None:
            return Change.UNKNOWN
        expected = self.earlier * (RECENT / EARLIER)
        if not self.recent:
            # A line that is written once, such as when a service starts, has not stopped.
            return Change.STOPPED if expected >= MIN_EXPECTED else Change.PAST
        if not self.earlier:
            return Change.NEW
        return Change.RARE if expected < RARE else Change.CONTINUING

    @property
    def unusual(self) -> bool:
        """Whether this may be about what is happening now, and not about something that is over."""
        if self.level in _FAILURES:
            return self.recent > 0  # an error that no longer happens is good news
        return self.change in {Change.NEW, Change.RARE, Change.STOPPED}


def rank_kinds(kinds: Sequence[LineKind]) -> list[LineKind]:
    """Most telling first: anything unusual, then by severity, then the rarest."""

    def key(kind: LineKind) -> tuple[bool, int, int]:
        severity = _LEVELS.index(kind.level) if kind.level in _LEVELS else len(_LEVELS)
        return not kind.unusual, severity, kind.recent

    return sorted(kinds, key=key)


def collect_logs(source: EvidenceSource, service: Service, window: Window) -> list[EvidenceItem]:
    recent = {(c.level, c.event): c.lines for c in source.event_counts(service, window.recent)}
    earlier = {(c.level, c.event): c.lines for c in source.event_counts(service, window.earlier)}
    kinds = rank_kinds(
        [
            LineKind(*key, recent.get(key, 0), earlier.get(key, 0) if earlier else None)
            for key in recent | earlier
        ]
    )
    reference = f"Loki: {log_query(service)} ({describe(window.recent)} UTC)"
    items = [_describe(source, service, kind, window) for kind in kinds[:MAX_KINDS]]
    if not recent:
        # Silence can matter as much as an error, so it is evidence too.
        note = f"{service} wrote no log lines from {describe(window.recent)} UTC."
        items.insert(0, EvidenceItem(EvidenceKind.LOG, reference, note, unusual=True))
    if len(kinds) > MAX_KINDS:
        note = f"{service} has {len(kinds) - MAX_KINDS} more kinds of log line, not shown here."
        items.append(EvidenceItem(EvidenceKind.LOG, reference, note))
    return items


def _describe(
    source: EvidenceSource, service: Service, kind: LineKind, window: Window
) -> EvidenceItem:
    name = f'"{_shorten(kind.event)}"' if kind.event else "lines with no event name"
    counts = _rate(kind.recent, window.recent)
    if kind.earlier is not None:
        counts += f" Before that: {_rate(kind.earlier, window.earlier)}"
    content = [f"{service} log, {kind.level or 'no level'}: {name}", counts, kind.change]
    # A line that has stopped can still be the one that matters, such as "paused" 12 minutes ago.
    period = window.recent if kind.recent else window.earlier
    lines = source.newest_lines(service, kind.level, kind.event, period, LINES_READ)
    if lines and len(lines) == (kind.recent or kind.earlier):
        content.append(f"First at {clock(lines[0].at)} UTC.")
    content += _details(lines)
    reference = f"Loki: {log_query(service, kind.level, kind.event)} ({describe(period)} UTC)"
    return EvidenceItem(EvidenceKind.LOG, reference, storable("\n".join(content)), kind.unusual)


def _rate(lines: int, period: Period) -> str:
    return f"{lines:,} in {period.minutes:.0f} minutes."


def _details(lines: list[LogLine]) -> list[str]:
    """Say what the lines have in common once, then show what differs in the newest few."""
    fields = [
        # Names are untrusted too. A line break in one could start a false piece of evidence.
        {_shorten(k): _shorten(v) for k, v in line.fields.items() if k not in _NOT_DETAILS}
        for line in lines
    ]
    same: dict[str, str] = {}
    if len(fields) > EXAMPLES:
        same = {k: v for k, v in fields[0].items() if all(f.get(k) == v for f in fields)}
    details = [f"The same in the newest {len(lines)}: {_list(same)}."] if same else []
    for line, values in list(zip(lines, fields, strict=True))[-EXAMPLES:]:
        different = {k: v for k, v in values.items() if k not in same}
        details.append(f"{clock(line.at)} UTC {_list(different)}".rstrip())
    return details


def _list(fields: dict[str, str]) -> str:
    text = ", ".join(f"{key}={value}" for key, value in fields.items())
    return text if len(text) <= MAX_DETAILS_LENGTH else f"{text[:MAX_DETAILS_LENGTH]} [...]"


def _shorten(value: Any) -> str:
    """Keep both ends of long text. The last line of a traceback says what went wrong."""
    text = " ".join(str(value).split())
    if len(text) <= MAX_VALUE_LENGTH:
        return text
    # A secret is found by the name before it, and the cut could separate the two.
    text = redact(text)
    if len(text) <= MAX_VALUE_LENGTH:
        return text
    return f"{text[:80]} [...] {text[-(MAX_VALUE_LENGTH - 80) :]}"
