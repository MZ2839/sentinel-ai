"""Runs migrations against the database in SENTINEL_DATABASE_URL, or one supplied by tests."""

from alembic import context

# These imports register the tables.
import sentinel.auth.models
import sentinel.core.audit
import sentinel.incidents.models
import sentinel.investigations.models
import sentinel.knowledge.models
import sentinel.remediation.models  # noqa: F401
from sentinel.core.config import Settings
from sentinel.core.db import Base, build_engine

database_url = context.config.attributes.get("database_url")
if database_url is None:
    database_url = Settings().database_url.get_secret_value()  # pyright: ignore[reportCallIssue]

engine = build_engine(database_url)
with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
