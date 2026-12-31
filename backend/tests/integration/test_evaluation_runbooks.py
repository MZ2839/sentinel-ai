"""The evaluation searches the real runbooks and must leave no trace in the database."""

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from evals.cases import Split, load_cases
from evals.run import gather, temporary_runbooks
from sentinel.knowledge.models import DocumentChunk, KnowledgeDocument

pytestmark = pytest.mark.integration


def count(session_factory: sessionmaker[Session]) -> tuple[int | None, int | None]:
    with session_factory() as session:
        return (
            session.scalar(select(func.count()).select_from(KnowledgeDocument)),
            session.scalar(select(func.count()).select_from(DocumentChunk)),
        )


def test_runbooks_are_searched_and_nothing_is_kept(
    session_factory: sessionmaker[Session], database_url: str
) -> None:
    paused = next(c for c in load_cases(Split.DEVELOPMENT) if c.id == "dev-02")
    with temporary_runbooks(database_url) as session:
        found = [item.source_ref for item in gather(paused, session).runbooks]
        assert count(session_factory) == (0, 0)  # nobody else can see them
    assert any(reference.startswith("Runbook: notifier-pausing") for reference in found), found
    assert count(session_factory) == (0, 0)


def test_nothing_is_kept_after_an_error(
    session_factory: sessionmaker[Session], database_url: str
) -> None:
    with pytest.raises(RuntimeError), temporary_runbooks(database_url):
        raise RuntimeError
    assert count(session_factory) == (0, 0)
