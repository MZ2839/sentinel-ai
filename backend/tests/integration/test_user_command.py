import io

import pytest
from fastapi.testclient import TestClient

from sentinel.auth.cli import main

pytestmark = pytest.mark.integration

ARGUMENTS = ["create", "--email", "Sam@Example.com", "--name", "Sam", "--role", "approver"]


@pytest.fixture(autouse=True)
def database(anonymous: TestClient, database_url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SENTINEL_DATABASE_URL", database_url)


def type_password(monkeypatch: pytest.MonkeyPatch, password: str) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO(password + "\n"))


def test_a_created_person_can_sign_in(
    anonymous: TestClient, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    type_password(monkeypatch, "correct horse battery")
    assert main(ARGUMENTS) == 0
    assert capsys.readouterr().out == "Created sam@example.com as approver.\n"

    body = {"email": "sam@example.com", "password": "correct horse battery"}
    assert anonymous.post("/api/v1/auth/login", json=body).json()["role"] == "approver"

    type_password(monkeypatch, "another long password")
    assert main(ARGUMENTS) == 1
    assert "already an account" in capsys.readouterr().err


def test_short_passwords_are_refused_and_not_repeated(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    type_password(monkeypatch, "hunter2")
    assert main(ARGUMENTS) == 1
    output = capsys.readouterr()
    assert "password: " in output.err
    assert "hunter2" not in output.err + output.out
