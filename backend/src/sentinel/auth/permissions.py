"""Roles and what each one may do. This table is the only place permissions are defined."""

from collections.abc import Mapping
from enum import StrEnum


class Role(StrEnum):
    VIEWER = "viewer"
    OPERATOR = "operator"
    APPROVER = "approver"


class Permission(StrEnum):
    VIEW = "view"
    MANAGE_INCIDENTS = "manage_incidents"
    APPROVE_ACTIONS = "approve_actions"


PERMISSIONS: Mapping[Role, frozenset[Permission]] = {
    Role.VIEWER: frozenset({Permission.VIEW}),
    Role.OPERATOR: frozenset({Permission.VIEW, Permission.MANAGE_INCIDENTS}),
    Role.APPROVER: frozenset(
        {Permission.VIEW, Permission.MANAGE_INCIDENTS, Permission.APPROVE_ACTIONS}
    ),
}


def is_allowed(role: Role, permission: Permission) -> bool:
    return permission in PERMISSIONS[role]
