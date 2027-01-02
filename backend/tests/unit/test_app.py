"""Behaviour that must hold when the database is down. Nothing listens on port 1."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from sentinel.api.app import create_app
from sentinel.api.openapi import describe
from sentinel.core.config import Settings

URL = "postgresql+psycopg://user:hunter2@127.0.0.1:1/none"


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(Settings(database_url=SecretStr(URL))))


def test_live_does_not_need_the_database(client: TestClient) -> None:
    response = client.get("/health/live")
    assert response.status_code == 200
    assert response.headers["X-Request-ID"]


def test_ready_reports_an_unreachable_database(
    client: TestClient, capsys: pytest.CaptureFixture[str]
) -> None:
    response = client.get("/health/ready")
    assert response.status_code == 503
    assert "hunter2" not in response.text + capsys.readouterr().out


def test_settings_hide_the_password() -> None:
    assert "hunter2" not in repr(Settings(database_url=SecretStr(URL)))


def test_the_web_page_was_made_for_this_version_of_the_api() -> None:
    """If this fails, follow the two steps at the top of api/openapi.py."""
    assert (Path(__file__).parents[3] / "frontend/openapi.json").read_text() == describe()
