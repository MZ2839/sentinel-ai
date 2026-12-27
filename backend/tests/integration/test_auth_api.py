from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from sentinel.auth.permissions import Role

pytestmark = pytest.mark.integration

LOGIN = "/api/v1/auth/login"
LOGOUT = "/api/v1/auth/logout"
ME = "/api/v1/auth/me"


def test_sign_in_and_out(client: TestClient) -> None:
    me = client.get(ME).json()
    assert (me["email"], me["role"]) == ("operator@example.com", "operator")
    assert "password_hash" not in me

    token = client.cookies["sentinel_session"]
    assert client.post(LOGOUT).status_code == 204
    assert "sentinel_session" not in client.cookies
    client.cookies.set("sentinel_session", token)  # a stolen copy of the old cookie
    assert client.get(ME).status_code == 401


def test_the_cookie_is_protected(anonymous: TestClient, client: TestClient) -> None:
    body = {"email": "operator@example.com", "password": "correct horse battery"}
    cookie = anonymous.post(LOGIN, json=body).headers["set-cookie"].lower()
    for attribute in ("httponly", "secure", "samesite=strict", "max-age=43200"):
        assert attribute in cookie


def test_wrong_passwords_are_refused_then_blocked(
    anonymous: TestClient, client: TestClient
) -> None:
    body = {"email": "operator@example.com", "password": "wrong"}
    statuses = [anonymous.post(LOGIN, json=body).status_code for _ in range(6)]
    assert statuses == [401] * 5 + [429]
    assert client.get(ME).status_code == 200  # people already signed in are not affected


@pytest.mark.parametrize(
    "body",
    [{}, {"email": "not an email", "password": "x"}, {"email": "a@b.c", "password": "x" * 129}],
)
def test_invalid_logins_are_rejected(anonymous: TestClient, body: dict[str, str]) -> None:
    assert anonymous.post(LOGIN, json=body).status_code == 422


@pytest.mark.parametrize("site", ["cross-site", "same-site"])
def test_other_websites_cannot_use_a_signed_in_browser(client: TestClient, site: str) -> None:
    # "same-site" includes any other program on localhost, which SameSite cookies do not stop.
    response = client.post(LOGOUT, headers={"Sec-Fetch-Site": site})
    assert response.status_code == 403
    assert client.get(ME, headers={"Sec-Fetch-Site": site}).status_code == 200


def test_our_own_pages_can(sign_in: Callable[[Role], TestClient]) -> None:
    client = sign_in(Role.VIEWER)
    assert client.post(LOGOUT, headers={"Sec-Fetch-Site": "same-origin"}).status_code == 204
