"""Every repair that may be suggested, by name, and which cause each one is for.

A repair that is not here cannot be suggested, approved or carried out. The model names a cause and
nothing else, so none of its words can choose an action, a target or a parameter.
"""

from collections.abc import Mapping
from enum import StrEnum
from typing import Any, NamedTuple

from sentinel.evidence.catalogue import Service
from sentinel.investigations.causes import Cause


class Action(StrEnum):
    RESUME_WORKER = "resume_worker"


class ActionDefinition(NamedTuple):
    title: str
    effect: str  # shown to the person who approves it
    target: Service


ACTIONS: Mapping[Action, ActionDefinition] = {
    Action.RESUME_WORKER: ActionDefinition(
        "Resume the notification worker",
        "Removes the pause, so that the worker starts sending the waiting emails."
        " Nothing is deleted. If the worker is not paused, nothing changes.",
        Service.NOTIFIER_WORKER,
    ),
}

REPAIRS: Mapping[Cause, Action] = {
    Cause.WORKER_PAUSED: Action.RESUME_WORKER,
}


def is_permitted(action: str, target: str, parameters: Mapping[str, Any]) -> bool:
    """Checked again just before a repair, because the catalogue may have changed since."""
    return action in set(Action) and target == ACTIONS[Action(action)].target and not parameters
