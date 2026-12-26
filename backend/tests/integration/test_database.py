"""Guarantees that must come from the database and not just from application code."""

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from sentinel.core.errors import VersionConflictError
from sentinel.incidents.models import Incident
from sentinel.incidents.schemas import IncidentCreate
from sentinel.incidents.service import create_incident, list_events, transition_incident
from sentinel.incidents.state_machine import Actor, IncidentStatus

pytestmark = pytest.mark.integration


@pytest.fixture
def incident(session_factory: sessionmaker[Session]) -> Incident:
    with session_factory() as session:
        data = IncidentCreate(title="Slow API", description="Timeouts")
        return create_incident(session, data, Actor.OPERATOR)


def test_simultaneous_changes_cannot_overwrite_each_other(
    session_factory: sessionmaker[Session], incident: Incident
) -> None:
    with session_factory() as first, session_factory() as second:
        # Both requests read version 1 before either one saves.
        first.get(Incident, incident.id)
        second.get(Incident, incident.id)

        transition_incident(
            first, incident.id, IncidentStatus.INVESTIGATING, Actor.OPERATOR, incident.version
        )
        with pytest.raises(VersionConflictError):
            transition_incident(
                second, incident.id, IncidentStatus.CLOSED, Actor.OPERATOR, incident.version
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


@pytest.mark.usefixtures("incident")
def test_database_rejects_an_unknown_status(engine: Engine) -> None:
    with pytest.raises(IntegrityError), engine.begin() as connection:
        connection.execute(text("UPDATE incidents SET status = 'fixed'"))


def test_migrations_match_the_models(engine: Engine, alembic_config: Config) -> None:
    command.check(alembic_config)


def test_migrations_are_reversible(engine: Engine, alembic_config: Config) -> None:
    command.downgrade(alembic_config, "base")
    assert inspect(engine).get_table_names() == ["alembic_version"]
    command.upgrade(alembic_config, "head")
