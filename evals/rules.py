"""The simplest thing that could work: a few rules and no model.

If these do as well as the model, the model adds nothing on these cases, and the results have to
say so. The comparison is not quite fair to the model. Whoever wrote the rules knew the three
email faults, and rules can only ever find what they were written for. The model chooses from 21
causes. There are no rules for the API faults on purpose, which shows what a new fault does to them.
"""

from sentinel.evidence.catalogue import METRICS, Metric, Service
from sentinel.evidence.items import Window
from sentinel.evidence.logs import LINES_READ
from sentinel.evidence.metrics import Verdict, summarise
from sentinel.evidence.sources import EvidenceSource
from sentinel.investigations.causes import Cause

# What the worker writes when it stops sending, and what that says about the cause.
_REASONS = {
    ("info", "consumption_paused"): Cause.WORKER_PAUSED,
    ("info", "consumption_resumed"): Cause.UNKNOWN,
    ("error", "notification_failed"): Cause.MALFORMED_MESSAGE,
}


def diagnose_by_rules(source: EvidenceSource, window: Window) -> Cause:
    """Return `unknown` when no rule fits, which sends the incident to a person."""

    def now(metric: Metric) -> Verdict:
        recent, earlier = (
            source.metric(metric, window.recent),
            source.metric(metric, window.earlier),
        )
        return summarise(recent, earlier, window.recent.end, METRICS[metric].min_change).verdict

    if now(Metric.QUEUE_LENGTH) is not Verdict.HIGHER:
        return Cause.UNKNOWN
    if now(Metric.EMAIL_RATE) in {Verdict.LOWER, Verdict.MISSING}:
        return _why_emails_stopped(source, window)
    if now(Metric.BOOKING_RATE) is Verdict.HIGHER:
        return Cause.TRAFFIC_SURGE
    return Cause.UNKNOWN


def _why_emails_stopped(source: EvidenceSource, window: Window) -> Cause:
    """The newest line that explains it wins, so an earlier fault is not blamed."""
    worker = Service.NOTIFIER_WORKER
    written = {(count.level, count.event) for count in source.event_counts(worker, window.recent)}
    newest = {
        cause: lines[-1].at
        for (level, event), cause in _REASONS.items()
        if (level, event) in written
        and (lines := source.newest_lines(worker, level, event, window.recent, LINES_READ))
    }
    return max(newest, key=lambda cause: newest[cause], default=Cause.UNKNOWN)
