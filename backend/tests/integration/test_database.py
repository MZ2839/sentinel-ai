"""Guarantees that must come from the database and not just from application code."""

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from sentinel.auth.models import User
from sentinel.auth.permissions import Role
from sentinel.core.audit import AuditAction, record
from sentinel.core.errors import VersionConflictError
from sentinel.incidents.models import Incident
from sentinel.incidents.schemas import IncidentCreate
from sentinel.incidents.service import create_incident, list_events, transition_incident
from sentinel.incidents.state_machine import SYSTEM, Caller, IncidentStatus

pytestmark = pytest.mark.integration


@pytest.fixture
def person(session_factory: sessionmaker[Session]) -> Caller:
    with session_factory.begin() as session:
        user = User(email="sam@example.com", name="Sam", role=Role.OPERATOR, password_hash="x")  # noqa: S106
        session.add(user)
        session.flush()
        return Caller.person(user.id)


@pytest.fixture
def incident(session_factory: sessionmaker[Session], person: Caller) -> Incident:
    with session_factory() as session:
        data = IncidentCreate(title="Slow API", description="Timeouts")
        return create_incident(session, data, person)


def test_simultaneous_changes_cannot_overwrite_each_other(
    session_factory: sessionmaker[Session], incident: Incident, person: Caller
) -> None:
    with session_factory() as first, session_factory() as second:
        # Both requests read version 1 before either one saves.
        first.get(Incident, incident.id)
        second.get(Incident, incident.id)

        transition_incident(
            first, incident.id, IncidentStatus.INVESTIGATING, person, incident.version
        )
        with pytest.raises(VersionConflictError):
            transition_incident(
                second, incident.id, IncidentStatus.CLOSED, person, incident.version
            )

    with session_factory() as session:
        saved = session.get_one(Incident, incident.id)
        assert saved.status is IncidentStatus.INVESTIGATING
        assert len(list_events(session, incident.id)) == 2  # the losing event was rolled back


@pytest.mark.parametrize(
    "statement",
    ["UPDATE incident_events SET actor = 'system'", "DELETE FROM incident_events"],
)
@pytest.mark.usefixtures("incident")
def test_timeline_is_append_only(engine: Engine, statement: str) -> None:
    with pytest.raises(DBAPIError, match="append-only"), engine.begin() as connection:
        connection.execute(text(statement))


def test_the_timeline_separates_people_from_the_system(
    engine: Engine, session_factory: sessionmaker[Session], incident: Incident, person: Caller
) -> None:
    with session_factory() as session:
        transition_incident(
            session, incident.id, IncidentStatus.INVESTIGATING, SYSTEM, incident.version
        )
        events = list_events(session, incident.id)
        assert [(e.actor, e.user_id) for e in events] == [
            ("operator", person.user_id),
            ("system", None),
        ]

    statement = text(
        "INSERT INTO incident_events (incident_id, event_type, actor, user_id, payload, created_at)"
        " VALUES (:incident, 'updated', 'system', :user, '{}', now())"
    )
    with (
        pytest.raises(IntegrityError, match="system_has_no_user"),
        engine.begin() as connection,
    ):
        connection.execute(statement, {"incident": incident.id, "user": person.user_id})


@pytest.mark.usefixtures("incident")
def test_database_rejects_an_unknown_status(engine: Engine) -> None:
    with pytest.raises(IntegrityError), engine.begin() as connection:
        connection.execute(text("UPDATE incidents SET status = 'fixed'"))


@pytest.mark.parametrize(
    "statement", ["UPDATE audit_log SET action = 'x'", "DELETE FROM audit_log"]
)
def test_audit_log_is_append_only(
    engine: Engine, session_factory: sessionmaker[Session], statement: str
) -> None:
    with session_factory() as session:
        record(session, AuditAction.LOGIN_FAILED, "user", "sam@example.com")
        session.commit()
    with pytest.raises(DBAPIError, match="append-only"), engine.begin() as connection:
        connection.execute(text(statement))


@pytest.mark.parametrize(("email", "role"), [("Sam@example.com", "viewer"), ("sam@x.com", "root")])
@pytest.mark.usefixtures("session_factory")
def test_database_rejects_invalid_users(engine: Engine, email: str, role: str) -> None:
    statement = text(
        "INSERT INTO users (id, email, name, password_hash, role, created_at)"
        " VALUES (gen_random_uuid(), :email, 'Sam', 'x', :role, now())"
    )
    with pytest.raises(IntegrityError), engine.begin() as connection:
        connection.execute(statement, {"email": email, "role": role})


def test_migrations_match_the_models(engine: Engine, alembic_config: Config) -> None:
    command.check(alembic_config)


def test_migrations_are_reversible(engine: Engine, alembic_config: Config) -> None:
    command.downgrade(alembic_config, "base")
    assert inspect(engine).get_table_names() == ["alembic_version"]
    command.upgrade(alembic_config, "head")
