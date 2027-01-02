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
    RESTART_API = "restart_api"
    ROLL_BACK_CONFIGURATION = "roll_back_configuration"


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
    Action.RESTART_API: ActionDefinition(
        "Restart the bookings API",
        "Stops the API and starts it again, which returns all of its database connections."
        " For a few seconds nobody can book or track a parcel. Whatever used up the connections"
        " is not repaired, so this can happen again.",
        Service.PARCELS_API,
    ),
    Action.ROLL_BACK_CONFIGURATION: ActionDefinition(
        "Roll back the settings of the bookings API",
        "Removes the settings that were deployed last, so that the standard ones apply again within"
        " seconds. Every setting in that deployment is undone, also those that were right."
        " If nothing was deployed, nothing changes.",
        Service.PARCELS_API,
    ),
}

REPAIRS: Mapping[Cause, Action] = {
    Cause.WORKER_PAUSED: Action.RESUME_WORKER,
    Cause.DATABASE_CONNECTIONS_EXHAUSTED: Action.RESTART_API,
    Cause.BAD_CONFIGURATION: Action.ROLL_BACK_CONFIGURATION,
}


def is_permitted(action: str, target: str, parameters: Mapping[str, Any]) -> bool:
    """Checked again just before a repair, because the catalogue may have changed since."""
    return action in set(Action) and target == ACTIONS[Action(action)].target and not parameters
