from threading import Event

import pytest
from sqlalchemy.exc import OperationalError

from sentinel.worker import run_until


def test_it_keeps_going_when_the_database_is_away(capsys: pytest.CaptureFixture[str]) -> None:
    stop = Event()
    calls: list[str] = []

    def work() -> bool:
        calls.append("called")
        if len(calls) == 1:
            raise OperationalError("SELECT 1", {}, Exception("password=hunter2"))
        stop.set()
        return True

    run_until(stop, work, wait_seconds=0)
    assert len(calls) == 2
    output = capsys.readouterr().out
    assert "database_unavailable" in output
    assert "hunter2" not in output


def test_it_does_not_wait_while_there_is_work() -> None:
    stop = Event()
    results = [True, True, True]

    def work() -> bool:
        results.pop()
        if not results:
            stop.set()
        return True

    run_until(stop, work, wait_seconds=60)  # one wait would take a minute
    assert results == []
