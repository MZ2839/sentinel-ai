"""Writes an incident report in Markdown. No model is used, and nothing here is guessed.

What people, logs and the model wrote is untrusted. It is escaped or put in a code block, so that
it cannot add a link, a picture or a heading that looks like part of the report.
"""

import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import UTC, datetime, timedelta

from sentinel.auth.models import User
from sentinel.incidents.models import EventType, Incident, IncidentEvent
from sentinel.incidents.state_machine import Actor, IncidentStatus
from sentinel.investigations.causes import MEANINGS, Cause
from sentinel.investigations.diagnosis import Outcome
from sentinel.investigations.models import Hypothesis, Investigation, InvestigationStatus
from sentinel.remediation.checks import CHECKS
from sentinel.remediation.models import (
    ExecutionStatus,
    RemediationExecution,
    RemediationRequest,
    RequestStatus,
)

# Markdown's own characters, and what turns plain words into a link or a mention on GitHub.
_SPECIAL = re.compile(r"[\\`*_\[\]<>|#~&@]|:(?=//)|(?<=www)\.", re.IGNORECASE)

_OUTCOMES = {
    Outcome.SUPPORTED: (
        "The cited evidence passed the checks. **This does not mean that the diagnosis is right.**"
    ),
    Outcome.UNSUPPORTED: "The cited evidence was **not enough** to act on.",
    Outcome.UNKNOWN: "**No cause was found.**",
}

_UNDECIDED = {
    RequestStatus.PENDING: "Nobody has decided yet.",
    RequestStatus.EXPIRED: "Nobody decided in time, so it was not carried out.",
    RequestStatus.WITHDRAWN: "The incident moved on before anyone decided. It was not carried out.",
}

_EXECUTIONS = {
    ExecutionStatus.QUEUED: "It is waiting to be carried out.",
    ExecutionStatus.REFUSED: "It was **refused** when the approval was checked again.",
    ExecutionStatus.STARTED: "It has started, and the result is not known yet.",
    ExecutionStatus.FAILED: "It was **not carried out**.",
    ExecutionStatus.UNKNOWN: "It **may or may not** have been carried out.",
}

_CHECK_TITLES = {check.key: check.title for checks in CHECKS.values() for check in checks}


def render(
    incident: Incident,
    events: Sequence[IncidentEvent],
    investigations: Sequence[Investigation],
    requests: Sequence[RemediationRequest],
    now: datetime,
) -> str:
    """Everything is given oldest first."""
    parts = [
        f"# {incident.reference}: {_plain(incident.title)}",
        "Sentinel AI wrote this from its stored records at"
        f" {_time(now)}. Only the explanations marked as such come from an AI model."
        " **The company and its faults are simulated.**",
        _table(("", ""), _facts(incident)),
        "## Result",
        _result(incident, events),
        "## What was reported",
        _quote(incident.description),
        "## What was found",
        *(_each(_investigation, investigations) or ["Nobody has investigated it."]),
        "## What was done",
        *(_each(_request, requests) or ["No repair was suggested."]),
        "## Timeline",
        _table(("Time (UTC)", "Who", "What"), [_event(event) for event in events]),
    ]
    if quoted := _each(_cited_evidence, investigations):
        parts += ["## Evidence", *quoted]  # last, because it is long
    return "\n\n".join(parts) + "\n"


def _each[T](write: Callable[[int, T], list[str]], records: Sequence[T]) -> list[str]:
    return [part for number, each in enumerate(records, start=1) for part in write(number, each)]


def _facts(incident: Incident) -> list[tuple[str, str]]:
    facts = [
        ("Status", _words(incident.status)),
        ("Severity", incident.severity.upper()),
        ("Service", _plain(incident.service.name) if incident.service else "Not given"),
        ("Reported by", _person(incident.reporter) if incident.reporter else "Not recorded"),
        ("Reported at", _time(incident.opened_at)),
    ]
    if incident.resolved_at:
        took = _duration(incident.resolved_at - incident.opened_at)
        facts.append(("Resolved at", f"{_time(incident.resolved_at)}, after {took}"))
    return facts


def _result(incident: Incident, events: Sequence[IncidentEvent]) -> str:
    """Say how it ended, and whether a measurement or only a person says so."""
    moves = [event for event in events if event.event_type is EventType.STATUS_CHANGED]
    # Closing comes after the end and does not say what the end was.
    endings = [move for move in moves if move.payload["to"] != IncidentStatus.CLOSED]
    if not endings:
        closed = incident.status is IncidentStatus.CLOSED
        return "**Closed without an investigation.**" if closed else "**Not investigated yet.**"
    last = endings[-1]
    note = f" {_plain(last.payload['note'])}" if last.payload.get("note") else ""
    if last.payload["to"] == IncidentStatus.RESOLVED:
        if last.actor is Actor.SYSTEM:
            return "**Resolved.** A repair was carried out, and measurements showed that it worked."
        return f"**Resolved by {_who(last)}.** No measurement confirms it.{note}"
    if last.payload["to"] == IncidentStatus.ESCALATED:
        return f"**Not resolved.** It was handed to a person.{note}"
    return f"**Not finished.** The incident is {_words(incident.status).lower()}."


def _investigation(number: int, found: Investigation) -> list[str]:
    parts = [f"### Investigation {number}, {_time(found.started_at or found.created_at)}"]
    if found.status is InvestigationStatus.FAILED:
        parts.append(f"**It failed.** {_plain(found.detail or 'No reason was recorded.')}")
    elif found.status is not InvestigationStatus.COMPLETED:
        parts.append(f"It is {found.status}.")
    elif found.outcome:
        parts.append(_OUTCOMES[found.outcome])

    for hypothesis in found.hypotheses:
        parts += _hypothesis(hypothesis)
    if found.evidence:
        cited = len(_cited(found))
        parts.append(
            f"Evidence collected: {_count(len(found.evidence), 'piece')}. Cited above: {cited}."
            + (" Those are quoted at the end." if cited else "")
        )
    if calls := found.model_calls:
        refused = sum(call.refused is not None for call in calls)
        parts.append(
            f"Questions to the model `{calls[0].model}`: {len(calls)}."
            f" Answers that were refused by the checks: {refused}."
            f" It read {sum(call.input_tokens for call in calls):,} tokens and wrote"
            f" {sum(call.output_tokens for call in calls):,}, in"
            f" {sum(call.milliseconds for call in calls) / 1000:.1f} seconds."
        )
        if cost := sum(call.cost_usd for call in calls):
            parts.append(f"The estimated cost was US${cost:.4f}.")
    return parts


def _hypothesis(hypothesis: Hypothesis) -> list[str]:
    known = hypothesis.cause in set(Cause)
    meaning = f" {MEANINGS[Cause(hypothesis.cause)]}" if known else ""
    rank = "Most likely cause" if hypothesis.rank == 1 else "Also possible"
    parts = [
        f"**{rank}: `{hypothesis.cause}`.**{meaning}",
        f"The AI model explained:\n\n{_quote(hypothesis.explanation)}",
    ]
    cited = [
        f"{words} {', '.join(labels)}."
        for words, labels in (
            ("Supported by", hypothesis.supports),
            ("Contradicted by", hypothesis.contradicts),
        )
        if labels
    ]
    return [*parts, " ".join(cited)] if cited else parts


def _cited(found: Investigation) -> set[str]:
    return {name for each in found.hypotheses for name in (*each.supports, *each.contradicts)}


def _cited_evidence(number: int, found: Investigation) -> list[str]:
    cited = _cited(found)
    quoted = [
        part
        for item in found.evidence
        if item.label in cited
        for part in (
            f"**{item.label}** ({item.kind}{', unusual' if item.unusual else ''})",
            _code(item.content),
        )
    ]
    return [f"### Cited by investigation {number}", *quoted] if quoted else []


def _request(number: int, request: RemediationRequest) -> list[str]:
    parts = [
        f"### Repair {number}: {_plain(request.title)}",
        f"Suggested for `{request.target}` at {_time(request.created_at)}.",
    ]
    if approval := request.approval:
        note = f" {_plain(approval.note)}" if approval.note else ""
        decided = f"{_person(approval.decider)} **{approval.decision}** it"
        parts.append(f"{decided} at {_time(approval.decided_at)}.{note}")
    else:
        parts.append(_UNDECIDED.get(request.status, f"It is {request.status}."))
    if request.execution:
        parts += _execution(request.execution)
    return parts


def _execution(execution: RemediationExecution) -> list[str]:
    if execution.status is ExecutionStatus.DONE:
        changed = "changed something" if execution.changed else "**changed nothing**"
        happened = f"It was carried out and {changed}."
    else:
        happened = _EXECUTIONS[execution.status]
    parts = [f"{happened} {_plain(execution.detail)}" if execution.detail else happened]
    if execution.verifications:
        rows = [
            (
                _CHECK_TITLES.get(each.check_key, f"`{each.check_key}`"),
                ", ".join(f"{value:g}" for value in each.observed) or "Nothing",
                "Yes" if each.passed else "**No**",
            )
            for each in execution.verifications
        ]
        parts.append("Measured afterwards, without asking the model:")
        parts.append(_table(("Check", "Readings", "Passed"), rows))
    elif execution.changed:
        parts.append("**It has not been measured, so nobody knows whether it worked.**")
    return parts


def _event(event: IncidentEvent) -> tuple[str, str, str]:
    data = event.payload
    match event.event_type:
        case EventType.CREATED:
            what = "Reported the incident"
        case EventType.UPDATED:
            changes = (
                f"{name} from {_plain(str(change['from'] or 'none'))}"
                f" to {_plain(str(change['to'] or 'none'))}"
                for name, change in data["changes"].items()
            )
            what = f"Changed {', '.join(changes)}"
        case EventType.STATUS_CHANGED:
            note = f". {_plain(data['note'])}" if data.get("note") else ""
            what = f"Moved it from {_words(data['from'])} to {_words(data['to'])}{note}"
        case EventType.INVESTIGATION_STARTED:
            what = "Asked for an investigation"
        case EventType.INVESTIGATION_FINISHED:
            outcome = f", {data['outcome']}" if data.get("outcome") else ""
            what = f"Finished the investigation: {data['status']}{outcome}"
        case EventType.REPAIR_FINISHED:
            what = f"Finished the repair {_repair(data)}: {data['status']}"
        case EventType.REPAIR_MEASURED:
            worked = "it worked" if data["worked"] else "it did not work"
            what = f"Measured the repair {_repair(data)}: {worked}"
        case EventType.REPAIR_EXPIRED:
            what = f"Let the request for {_repair(data)} expire"
        case EventType.REPAIR_SUGGESTED | EventType.REPAIR_APPROVED | EventType.REPAIR_REJECTED:
            verb = event.event_type.removeprefix("repair_").capitalize()
            what = f"{verb} the repair {_repair(data)}"
    return _time(event.created_at, zone=False), _who(event), what


def _repair(data: Mapping[str, object]) -> str:
    return f"`{data['action']}`"


def _who(event: IncidentEvent) -> str:
    if event.actor is Actor.SYSTEM:
        return "Sentinel AI"
    return _person(event.user) if event.user else "a person"  # from before login existed


def _person(user: User) -> str:
    return _plain(user.name)


def _words(status: str) -> str:
    return status.replace("_", " ").capitalize()


def _count(number: int, thing: str) -> str:
    return f"{number} {thing}" if number == 1 else f"{number} {thing}s"


def _time(at: datetime, *, zone: bool = True) -> str:
    return at.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S") + (" UTC" if zone else "")


def _duration(length: timedelta) -> str:
    minutes, seconds = divmod(round(length.total_seconds()), 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{_count(hours, 'hour')} {_count(minutes, 'minute')}"
    return f"{_count(minutes, 'minute')} {_count(seconds, 'second')}"


def _plain(text: str) -> str:
    """One line in which nothing is Markdown."""
    return _SPECIAL.sub(r"\\\g<0>", " ".join(text.split()))


def _quote(text: str) -> str:
    """Keep the paragraphs. The mark in front of each line shows that it is somebody's words."""
    return "\n>\n".join(f"> {_plain(line)}" for line in text.splitlines() if line.strip())


def _code(text: str) -> str:
    """The fence is longer than any in the text, so the text cannot end it."""
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}text\n{text}\n{fence}"


def _table(head: Sequence[str], rows: Iterable[Sequence[str]]) -> str:
    lines = [head, ["---"] * len(head), *rows]
    return "\n".join(f"| {' | '.join(line)} |" for line in lines)
