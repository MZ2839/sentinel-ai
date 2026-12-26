"""The expected table is written out separately so that a mistaken edit to the rules is caught."""

from itertools import product

import pytest

from sentinel.core.errors import InvalidTransitionError
from sentinel.incidents.state_machine import (
    TRANSITIONS,
    Actor,
    IncidentStatus,
    allowed_transitions,
    ensure_transition,
)

S = IncidentStatus

OPERATOR_MOVES = {
    (S.OPEN, S.INVESTIGATING),
    (S.OPEN, S.ESCALATED),
    (S.OPEN, S.CLOSED),
    (S.INVESTIGATING, S.RESOLVED),
    (S.INVESTIGATING, S.ESCALATED),
    (S.AWAITING_APPROVAL, S.ESCALATED),
    (S.ESCALATED, S.INVESTIGATING),
    (S.ESCALATED, S.RESOLVED),
    (S.RESOLVED, S.CLOSED),
    (S.RESOLVED, S.INVESTIGATING),
}
SYSTEM_MOVES = {
    (S.OPEN, S.INVESTIGATING),
    (S.OPEN, S.ESCALATED),
    (S.INVESTIGATING, S.AWAITING_APPROVAL),
    (S.INVESTIGATING, S.ESCALATED),
    (S.AWAITING_APPROVAL, S.REMEDIATING),
    (S.AWAITING_APPROVAL, S.INVESTIGATING),
    (S.AWAITING_APPROVAL, S.ESCALATED),
    (S.REMEDIATING, S.VERIFYING),
    (S.REMEDIATING, S.ESCALATED),
    (S.VERIFYING, S.RESOLVED),
    (S.VERIFYING, S.ESCALATED),
}
EXPECTED = {Actor.OPERATOR: OPERATOR_MOVES, Actor.SYSTEM: SYSTEM_MOVES}


@pytest.mark.parametrize(("actor", "current", "target"), list(product(Actor, S, S)))
def test_every_combination(actor: Actor, current: S, target: S) -> None:
    if (current, target) in EXPECTED[actor]:
        ensure_transition(current, target, actor)
    else:
        with pytest.raises(InvalidTransitionError):
            ensure_transition(current, target, actor)


def test_every_status_has_rules() -> None:
    assert set(TRANSITIONS) == set(S)


def test_operator_cannot_skip_approval() -> None:
    assert S.REMEDIATING not in allowed_transitions(S.AWAITING_APPROVAL, Actor.OPERATOR)


def test_closed_is_final() -> None:
    assert all(allowed_transitions(S.CLOSED, actor) == [] for actor in Actor)
