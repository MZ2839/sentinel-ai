"""Database engine, sessions and the base class for models."""

from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import Engine, Enum, MetaData, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

# Predictable constraint names let migrations refer to them reliably.
NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def utc_now() -> datetime:
    return datetime.now(UTC)


def get_locked[Row: Base](session: Session, row: type[Row], key: UUID) -> Row:
    """Make others wait, and read the row as it is now.

    Without `populate_existing`, a row that was read before the wait keeps its old values.
    """
    return session.get_one(row, key, with_for_update=True, populate_existing=True)


def storable(text: str) -> str:
    """Replace what JSON allows and PostgreSQL refuses: NUL, and half of a surrogate pair.

    For text that nobody can correct, such as a log line or the words of a model.
    """
    return text.replace("\x00", "\ufffd").encode(errors="replace").decode()


def _values(members: type[StrEnum]) -> list[str]:
    return [member.value for member in members]


def text_enum(enum: type[StrEnum], name: str) -> Enum:
    """Store an enum as text with a CHECK constraint, which is easier to migrate than a PG enum."""
    return Enum(
        enum,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=32,
        values_callable=_values,
    )


def build_engine(database_url: str) -> Engine:
    return create_engine(
        database_url,
        # Replaces connections that died while idle, e.g. after a database restart.
        pool_pre_ping=True,
        # Without the time zone, times are returned in whatever zone the server is set to.
        connect_args={"connect_timeout": 5, "options": "-c timezone=UTC"},
    )


def build_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine, expire_on_commit=False)
