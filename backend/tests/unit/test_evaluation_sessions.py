"""Checks how the held-out cases are recorded. A stand-in takes the place of the company."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx2
import pytest

from evals import sessions
from evals.cases import ROOT, load_cases
from evals.sessions import Company, Session, load_sessions, play, play_all
from sentinel.remediation.catalogue import Action

QUEUE = {"description": "The queue is short", "source": "prometheus", "query": "queue", "below": 50}
ERRORS = {"description": "There are errors", "source": "loki", "query": "errors", "above": 0}


class StandIn(Company):
    """Notes what it is asked to do. `unmet` holds what each health check finds, in turn."""

    def __init__(self, unmet: list[list[str]] | None = None) -> None:
        super().__init__("test", 1)
        self.asked: list[str] = []
        self._unmet = unmet or []

    def compose(self, *arguments: str) -> str:
        if arguments[0] == "port":
            return "127.0.0.1:1"
        self.asked.append(" ".join(arguments[:1] if arguments[0] != "exec" else arguments[2:]))
        return ""

    def repair(self, action: Action) -> str:
        self.asked.append(f"repair {action}")
        return ""

    def failing(self, conditions: list[dict[str, Any]]) -> list[str]:
        return self._unmet.pop(0) if self._unmet else []


@pytest.fixture(autouse=True)
def slept(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Nothing really waits, and nothing reads a real Prometheus."""
    seconds: list[float] = []
    monkeypatch.setattr(sessions.time, "sleep", seconds.append)

    def save(source: object, at: object, path: Path) -> None:
        path.write_text("new")

    monkeypatch.setattr(sessions, "record", save)
    return seconds


def replies(value: float | None) -> Callable[[httpx2.Request], httpx2.Response]:
    result = [] if value is None else [{"value": [0, str(value)]}]
    return lambda request: httpx2.Response(200, json={"data": {"result": result}})


def test_the_sessions_make_every_case_that_has_no_other_recording() -> None:
    made = [case for session in load_sessions() for case in session.cases]
    older = {"dev-05", "dev-07"}  # made by hand, before there were sessions
    assert sorted(made) == [c.id for c in load_cases() if not c.at and c.id not in older]


def test_no_session_mixes_the_halves() -> None:
    """Cases of one session share their history, so a mixed one would give answers away."""
    split = {case.id: case.split for case in load_cases()}
    for session in load_sessions():
        assert len({split[case] for case in session.cases}) == 1, session.id


def test_every_step_can_be_played() -> None:
    faults = {path.stem for path in (ROOT / "scenarios").glob("kp-*.toml")}
    for session in load_sessions():
        for step, value in session.steps:
            assert step in {"wait", "start", "case", "repair", "reset"}
            assert step != "start" or value in faults
            assert step != "repair" or not value or value in set(Action)


def test_no_case_can_look_back_to_the_moment_its_company_started() -> None:
    """Evidence covers 70 minutes, so every session begins with a longer quiet time."""
    for session in load_sessions():
        step, minutes = session.steps[0]
        assert step == "wait"
        assert int(minutes) > 70


def test_the_steps_are_played_in_order(tmp_path: Path, slept: list[float]) -> None:
    steps = [("wait", "75"), ("start", "kp-q1"), ("wait", "2"), ("case", "a"), ("repair", "")]
    steps += [("repair", "restart_api")]
    company = StandIn()
    play(Session("s", [*steps, ("case", "b"), ("reset", "")]), company, tmp_path, speed=1)
    assert company.asked == [
        "down",  # what an earlier try left behind would be part of the evidence
        "up",
        "fault-injector fault reset",
        "fault-injector fault start kp-q1",
        "repair resume_worker",
        "repair restart_api",
        "fault-injector fault reset",
        "down",
    ]
    assert slept == [75 * 60, 2 * 60]
    assert sorted(path.name for path in tmp_path.iterdir()) == ["a.json", "b.json"]


def test_a_repaired_fault_is_ended_before_the_next_one_and_not_sooner(tmp_path: Path) -> None:
    """A reset deletes the waiting emails, which a real repair would leave to be sent."""
    steps = [("start", "kp-q1"), ("repair", ""), ("case", "a"), ("start", "kp-q3"), ("reset", "")]
    company = StandIn()
    play(Session("s", [*steps, ("start", "kp-q2")]), company, tmp_path, speed=1)
    assert company.asked[3:-1] == [
        "fault-injector fault start kp-q1",
        "repair resume_worker",
        "fault-injector fault reset",
        "fault-injector fault start kp-q3",
        "fault-injector fault reset",
        "fault-injector fault start kp-q2",
    ]


def test_a_saved_recording_is_never_replaced(tmp_path: Path) -> None:
    (tmp_path / "a.json").write_text("old")
    play(Session("s", [("case", "a")]), StandIn(), tmp_path, speed=1)
    assert (tmp_path / "a.json").read_text() == "old"


def test_a_fault_waits_until_the_company_is_healthy(tmp_path: Path, slept: list[float]) -> None:
    company = StandIn(unmet=[["The queue is short"], []])
    play(Session("s", [("start", "kp-q1")]), company, tmp_path, speed=1)
    assert slept == [5]
    assert "fault-injector fault start kp-q1" in company.asked


def test_no_fault_is_started_in_a_company_that_stays_unhealthy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sessions, "SETTLE_SECONDS", -1)
    company = StandIn(unmet=[["The queue is short"]])
    with pytest.raises(RuntimeError, match="The queue is short"):
        play(Session("s", [("start", "kp-q1")]), company, tmp_path, speed=1)
    assert "fault-injector fault start kp-q1" not in company.asked


def test_a_session_that_fails_does_not_stop_the_others(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def stand_in(project: str, number: int) -> StandIn:
        return StandIn()

    def numbers(count: int) -> list[int]:
        return list(range(count))

    monkeypatch.setattr(sessions, "Company", stand_in)
    monkeypatch.setattr(sessions, "unused_numbers", numbers)
    bad, good = Session("bad", [("dance", "")]), Session("good", [("case", "a")])
    assert play_all([bad, good], tmp_path, 1, "test") == ["bad: There is no step called dance."]
    assert (tmp_path / "a.json").exists()


@pytest.mark.parametrize(
    ("condition", "value", "holds"),
    [
        (QUEUE, 49, True),
        (QUEUE, 50, False),
        (QUEUE, None, False),
        (ERRORS, 1, True),
        (ERRORS, 0, False),
    ],
)
def test_a_condition_without_data_never_holds(
    condition: dict[str, Any], value: float | None, holds: bool
) -> None:
    company = Company("test", 1)
    for client in ("prometheus", "loki"):
        transport = httpx2.MockTransport(replies(value))
        setattr(company, client, httpx2.Client(base_url="http://test", transport=transport))
    assert company.failing([condition]) == ([] if holds else [condition["description"]])


def test_every_copy_has_its_own_name_addresses_and_ports(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Number 1 belongs to a copy that an earlier run left behind."""
    ports = {"test-s-1": "127.0.0.1:40001", "test-s-2": "127.0.0.1:40002"}
    numbers: dict[str, str] = {}
    copies: list[Company] = []

    def run(command: list[str], env: dict[str, str], **_: object) -> object:
        match command[1:3]:
            case ["network", "ls"]:
                reply = "a b"
            case ["network", "inspect"]:
                reply = "172.17.0.0/16\n10.231.1.0/27\n"
            case _:
                numbers[command[3]] = env["SESSION_NUMBER"]
                reply = ports[command[3]] + "\n"
        return type("Result", (), {"returncode": 0, "stdout": reply})

    def start(session: Session, company: Company, folder: Path, speed: int) -> None:
        company.start()
        copies.append(company)

    monkeypatch.setattr(sessions.subprocess, "run", run)
    monkeypatch.setattr(sessions, "play", start)
    assert play_all([Session("s-1", []), Session("s-2", [])], tmp_path, 1, "test") == []
    assert numbers == {"test-s-1": "2", "test-s-2": "3"}
    for company in copies:
        assert company.prometheus.base_url == f"http://{ports[company.project]}"
        assert company.loki.base_url == f"http://{ports[company.project]}"
