"""Fixtures for tests that use a real PostgreSQL database.

Set SENTINEL_TEST_DATABASE_URL to a database whose name ends in "_test". Its
incidents and users are erased before every test.
"""

import os
from collections.abc import Callable, Iterator
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Engine, make_url, text
from sqlalchemy.orm import Session, sessionmaker

from sentinel.api.app import create_app
from sentinel.auth.models import User
from sentinel.auth.passwords import hash_password
from sentinel.auth.permissions import Role
from sentinel.core.config import Settings
from sentinel.core.db import build_engine, build_session_factory, utc_now
from sentinel.incidents.models import Incident
from sentinel.incidents.schemas import IncidentCreate
from sentinel.incidents.service import create_incident
from sentinel.incidents.state_machine import SYSTEM, IncidentStatus
from sentinel.investigations.models import Investigation, InvestigationStatus
from sentinel.remediation.catalogue import Action
from sentinel.remediation.service import suggest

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
            text(
                "TRUNCATE incidents, incident_events, users, user_sessions, audit_log,"
                " knowledge_documents, document_chunks, investigations, evidence,"
                " hypotheses, hypothesis_evidence, model_calls, remediation_requests, approvals,"
                " remediation_executions, verifications"
            )
        )
    return build_session_factory(engine)


@pytest.fixture
def app(session_factory: sessionmaker[Session], database_url: str) -> FastAPI:
    return create_app(Settings(database_url=SecretStr(database_url)))


@pytest.fixture
def anonymous(app: FastAPI) -> Iterator[TestClient]:
    # HTTPS, because the login cookie is only sent over HTTPS by default.
    with TestClient(app, base_url="https://testserver") as client:
        yield client


PASSWORD = "correct horse battery"  # noqa: S105


@pytest.fixture(scope="session")
def password_hash() -> str:
    """Hashing is slow on purpose, so all test users share one hash."""
    return hash_password(PASSWORD)


@pytest.fixture
def sign_in(
    app: FastAPI,
    anonymous: TestClient,  # starts and stops the app
    session_factory: sessionmaker[Session],
    password_hash: str,
) -> Callable[[Role], TestClient]:
    """Create a person with a role and return a browser in which they have signed in."""

    def create(role: Role) -> TestClient:
        email = f"{role}@example.com"
        with session_factory.begin() as session:
            name = role.capitalize()
            session.add(User(email=email, name=name, role=role, password_hash=password_hash))
        client = TestClient(app, base_url="https://testserver")
        login = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
        assert login.status_code == 200, login.text
        return client

    return create


@pytest.fixture
def client(sign_in: Callable[[Role], TestClient]) -> TestClient:
    return sign_in(Role.OPERATOR)


@pytest.fixture
def approver(sign_in: Callable[[Role], TestClient]) -> TestClient:
    return sign_in(Role.APPROVER)


@pytest.fixture
def suggest_repair(session_factory: sessionmaker[Session]) -> Callable[[UUID], None]:
    """Act as if an investigation had just found that the worker is paused."""

    def suggest_it(incident_id: UUID) -> None:
        with session_factory() as session:
            incident = session.get_one(Incident, incident_id)
            incident.status = IncidentStatus.INVESTIGATING
            found = Investigation(id=uuid4(), incident_id=incident_id)
            found.status = InvestigationStatus.COMPLETED
            session.add(found)
            session.flush()
            suggest(session, incident, found.id, Action.RESUME_WORKER, utc_now())
            session.commit()

    return suggest_it


@pytest.fixture
def incident_id(
    session_factory: sessionmaker[Session], suggest_repair: Callable[[UUID], None]
) -> UUID:
    """An incident with a repair that waits for a person."""
    with session_factory() as session:
        data = IncidentCreate(title="No emails", description="Bookings work.")
        incident_id = create_incident(session, data, SYSTEM).id
    suggest_repair(incident_id)
    return incident_id
