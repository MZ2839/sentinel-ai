from pathlib import Path

import pytest
from sqlalchemy import Engine, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from sentinel.core.errors import InvalidRunbookError
from sentinel.knowledge.cli import main
from sentinel.knowledge.documents import Runbook, parse_runbook
from sentinel.knowledge.models import KnowledgeDocument
from sentinel.knowledge.search import search_runbooks
from sentinel.knowledge.service import LoadResult, load_runbooks

pytestmark = pytest.mark.integration


def runbook(
    slug: str = "pumps", version: int = 1, text: str = "Prime the pump.", details: str = ""
) -> Runbook:
    return parse_runbook(slug, f"---\ntitle: Pumps\nversion: {version}\n{details}---\n{text}\n")


@pytest.fixture
def load(session_factory: sessionmaker[Session]) -> "Loader":
    return Loader(session_factory)


class Loader:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._sessions = session_factory

    def __call__(self, *runbooks: Runbook) -> LoadResult:
        with self._sessions() as session:
            return load_runbooks(session, runbooks)

    def stored(self) -> list[tuple[str, int, str]]:
        with self._sessions() as session:
            documents = session.scalars(
                select(KnowledgeDocument).order_by(
                    KnowledgeDocument.slug, KnowledgeDocument.version
                )
            )
            return [(d.slug, d.version, d.status.value) for d in documents]

    def found(self, words: str) -> list[str]:
        with self._sessions() as session:
            return [section.content for section in search_runbooks(session, words)]


def test_loading_again_changes_nothing(load: Loader) -> None:
    assert load(runbook()).added == ["pumps"]
    assert load(runbook()) == LoadResult([], ["pumps"], [], [])
    assert load.stored() == [("pumps", 1, "current")]


def test_changed_text_needs_a_new_version_and_nothing_else_is_saved(load: Loader) -> None:
    load(runbook())
    with pytest.raises(InvalidRunbookError, match="must go up from 1"):
        load(runbook("another"), runbook(text="Drain the pump."))
    assert load.stored() == [("pumps", 1, "current")]


def test_a_new_version_replaces_the_old_one_in_searches_and_keeps_it(load: Loader) -> None:
    load(runbook())
    load(runbook(version=2, text="Drain the pump."))
    assert load.stored() == [("pumps", 1, "retired"), ("pumps", 2, "current")]
    assert load.found("pump") == ["Drain the pump."]

    with pytest.raises(InvalidRunbookError, match="version 2 is already loaded"):
        load(runbook())


def test_a_runbook_whose_file_is_gone_is_retired_and_can_come_back(load: Loader) -> None:
    load(runbook(), runbook("valves", text="Open the valve."))
    assert load(runbook()).retired == ["valves"]
    assert load.found("valve") == []
    assert load(runbook(), runbook("valves", text="Open the valve.")).restored == ["valves"]
    assert load.found("valve") == ["Open the valve."]


def test_a_runbook_can_be_retired_without_a_new_version(load: Loader) -> None:
    load(runbook())
    assert load(runbook(details="status: retired\n")).retired == ["pumps"]
    assert load.found("pump") == []


def test_an_unknown_service_is_refused(load: Loader) -> None:
    with pytest.raises(InvalidRunbookError, match="no service called 'pump-api'"):
        load(runbook(details="service: pump-api\n"))


def test_the_database_allows_one_current_version(engine: Engine, load: Loader) -> None:
    load(runbook())
    load(runbook(version=2, text="Drain the pump."))
    with (
        pytest.raises(IntegrityError, match="one_current"),
        engine.begin() as connection,
    ):
        connection.execute(text("UPDATE knowledge_documents SET status = 'current'"))


@pytest.mark.usefixtures("load")
def test_the_command_loads_and_searches(
    tmp_path: Path,
    database_url: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("SENTINEL_DATABASE_URL", database_url)
    (tmp_path / "pumps.md").write_text("---\ntitle: Pumps\nversion: 1\n---\nPrime the pump.\n")
    assert main(["load", str(tmp_path)]) == 0
    assert "added: pumps" in capsys.readouterr().out
    assert main(["search", "pump"]) == 0
    assert "pumps v1  Pumps" in capsys.readouterr().out

    assert main(["load", str(tmp_path / "missing")]) == 1
    assert main(["search", "pump", "--service", "nothing"]) == 1
    assert main(["search", "pump"]) == 0
    assert "pumps v1" in capsys.readouterr().out  # the mistyped folder retired nothing
