"""Incident states and the rules for moving between them.

This table is the only place transitions are defined. Each one also names who may make it.
Steps that depend on an approval or a measurement are reserved for the system, so an API
client cannot skip approval by asking for the Remediating state directly.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID

from sentinel.core.errors import InvalidTransitionError


class IncidentStatus(StrEnum):
    OPEN = "open"
    INVESTIGATING = "investigating"
    AWAITING_APPROVAL = "awaiting_approval"
    REMEDIATING = "remediating"
    VERIFYING = "verifying"
    RESOLVED = "resolved"
    ESCALATED = "escalated"
    CLOSED = "closed"


class Actor(StrEnum):
    OPERATOR = "operator"  # any person. Their role is checked before they get this far.
    SYSTEM = "system"


@dataclass(frozen=True)
class Caller:
    """Who is making a change: a signed-in person, or the system itself."""

    actor: Actor
    user_id: UUID | None = None

    @classmethod
    def person(cls, user_id: UUID) -> "Caller":
        return cls(Actor.OPERATOR, user_id)


SYSTEM = Caller(Actor.SYSTEM)


_OPERATOR = frozenset({Actor.OPERATOR})
_SYSTEM = frozenset({Actor.SYSTEM})
_EITHER = _OPERATOR | _SYSTEM

_S = IncidentStatus

TRANSITIONS: Mapping[IncidentStatus, Mapping[IncidentStatus, frozenset[Actor]]] = {
    _S.OPEN: {
        _S.INVESTIGATING: _EITHER,
        _S.ESCALATED: _EITHER,
        _S.CLOSED: _OPERATOR,  # duplicate or invalid
    },
    _S.INVESTIGATING: {
        _S.AWAITING_APPROVAL: _SYSTEM,
        _S.RESOLVED: _OPERATOR,  # a person confirms that nothing needs fixing
        _S.ESCALATED: _EITHER,
    },
    _S.AWAITING_APPROVAL: {
        _S.REMEDIATING: _SYSTEM,  # only after a recorded approval
        _S.INVESTIGATING: _SYSTEM,  # rejected or expired
        _S.ESCALATED: _EITHER,
    },
    _S.REMEDIATING: {
        _S.VERIFYING: _SYSTEM,
        _S.ESCALATED: _SYSTEM,
    },
    _S.VERIFYING: {
        _S.RESOLVED: _SYSTEM,  # only after measured checks pass
        _S.ESCALATED: _SYSTEM,
    },
    _S.ESCALATED: {
        _S.INVESTIGATING: _OPERATOR,
        _S.RESOLVED: _OPERATOR,
    },
    _S.RESOLVED: {
        _S.CLOSED: _OPERATOR,
        _S.INVESTIGATING: _OPERATOR,  # reopened
    },
    _S.CLOSED: {},
}


def allowed_transitions(current: IncidentStatus, actor: Actor) -> list[IncidentStatus]:
    return [target for target, actors in TRANSITIONS[current].items() if actor in actors]


def ensure_transition(current: IncidentStatus, target: IncidentStatus, actor: Actor) -> None:
    """Raise InvalidTransitionError unless `actor` may move an incident to `target`."""
    actors = TRANSITIONS[current].get(target)
    if actors is None:
        raise InvalidTransitionError(f"An incident cannot move from {current} to {target}.")
    if actor not in actors:
        raise InvalidTransitionError(
            f"The move from {current} to {target} cannot be made by the {actor}."
        )
