"""Fixtures for tests that use a real PostgreSQL database.

Set SENTINEL_TEST_DATABASE_URL to a database whose name ends in "_test". Its
incidents and users are erased before every test.
"""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Engine, make_url, text
from sqlalchemy.orm import Session, sessionmaker

from sentinel.api.app import create_app
from sentinel.core.config import Settings
from sentinel.core.db import build_engine, build_session_factory

BACKEND = Path(__file__).parents[2]


@pytest.fixture(scope="session")
def database_url() -> str:
    url = os.environ.get("SENTINEL_TEST_DATABASE_URL")
    if not url:
        message = "SENTINEL_TEST_DATABASE_URL is not set"
        if os.environ.get("CI"):
            pytest.fail(message)  # never let CI pass by skipping these
        pytest.skip(message)
    if not (make_url(url).database or "").endswith("_test"):
        pytest.fail("The test database name must end in _test, because its data is erased")
    return url


@pytest.fixture(scope="session")
def alembic_config(database_url: str) -> Config:
    config = Config(BACKEND / "alembic.ini")
    config.attributes["database_url"] = database_url
    return config


@pytest.fixture(scope="session")
def engine(database_url: str, alembic_config: Config) -> Iterator[Engine]:
    command.upgrade(alembic_config, "head")
    engine = build_engine(database_url)
    yield engine
    engine.dispose()


@pytest.fixture
def session_factory(engine: Engine) -> sessionmaker[Session]:
    with engine.begin() as connection:
        # A test that leaves a session open would otherwise make this wait forever.
        connection.execute(text("SET LOCAL lock_timeout = '5s'"))
        connection.execute(
            text("TRUNCATE incidents, incident_events, users, user_sessions, audit_log")
        )
    return build_session_factory(engine)


@pytest.fixture
def client(session_factory: sessionmaker[Session], database_url: str) -> Iterator[TestClient]:
    with TestClient(create_app(Settings(database_url=SecretStr(database_url)))) as client:
        yield client
