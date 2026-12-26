"""The expected table is written out separately so that a mistaken edit to the rules is caught."""

from itertools import product

import pytest

from sentinel.auth.permissions import Permission, Role, is_allowed

EXPECTED = {
    (Role.VIEWER, Permission.VIEW),
    (Role.OPERATOR, Permission.VIEW),
    (Role.OPERATOR, Permission.MANAGE_INCIDENTS),
    (Role.APPROVER, Permission.VIEW),
    (Role.APPROVER, Permission.MANAGE_INCIDENTS),
    (Role.APPROVER, Permission.APPROVE_ACTIONS),
}


@pytest.mark.parametrize(("role", "permission"), list(product(Role, Permission)))
def test_permission_table(role: Role, permission: Permission) -> None:
    assert is_allowed(role, permission) is ((role, permission) in EXPECTED)
