"""Checks every route in the app, so a new one that is left unprotected fails here."""

import re
from collections.abc import Callable, Iterator
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute, iter_route_contexts
from fastapi.testclient import TestClient

from sentinel.auth.permissions import Role

pytestmark = pytest.mark.integration

# The only routes that work without signing in. Adding to this list should be a decision.
PUBLIC = {
    ("GET", "/health/live"),
    ("GET", "/health/ready"),
    ("POST", "/api/v1/auth/login"),
    ("POST", "/api/v1/auth/logout"),
}
# What the API looks like is not a secret, because the code is public. It contains no data.
DESCRIPTION = {"/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc"}


def protected_routes(app: FastAPI) -> Iterator[tuple[str, str]]:
    routes = list(iter_route_contexts(app.routes))
    # Anything of another kind, such as a mounted app or a folder of files, is not checked below.
    assert {r.path for r in routes if not isinstance(r.original_route, APIRoute)} == DESCRIPTION
    found = {
        (method, route.path)
        for route in routes
        if isinstance(route.original_route, APIRoute) and route.path
        for method in route.methods or ()
    }
    assert found >= PUBLIC  # proves that this is looking at the real routes
    for method, path in sorted(found - PUBLIC):
        yield method, re.sub(r"\{\w+_id\}", str(uuid4()), path)


def test_everything_else_needs_a_login(app: FastAPI, anonymous: TestClient) -> None:
    results = {r: anonymous.request(*r).status_code for r in protected_routes(app)}
    assert len(results) >= 11
    assert set(results.values()) == {401}, results


def test_viewers_can_read_but_not_change_anything(
    app: FastAPI, sign_in: Callable[[Role], TestClient]
) -> None:
    viewer = sign_in(Role.VIEWER)
    for method, path in protected_routes(app):
        status = viewer.request(method, path).status_code
        if method == "GET":
            assert status in {200, 404}, (method, path)
        else:
            assert status == 403, (method, path)


@pytest.mark.parametrize("role", [Role.OPERATOR, Role.APPROVER])
def test_operators_and_approvers_can_report_incidents(
    sign_in: Callable[[Role], TestClient], role: Role
) -> None:
    body = {"title": "Slow API", "description": "Timeouts"}
    assert sign_in(role).post("/api/v1/incidents", json=body).status_code == 201
