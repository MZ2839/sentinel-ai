"""Plays the sessions in cases.toml and records their cases. From the project folder:

uv run --project backend python -m evals.sessions --rehearse    # minutes, and saves nothing
uv run --project backend python -m evals.sessions               # up to two hours

Every session gets its own copy of the simulated company, so all of them can run at once without
sharing any history. The copies are removed afterwards. The computer has to stay awake.

A run that is cut short leaves its copies behind, and the next run replaces them. Use --copies with
another name to leave them alone.

Sessions whose cases all have a recording are left out. This never asks a model and never scores
anything. A held-out case may only be scored once.
"""

import argparse
import subprocess
import sys
import time
import tomllib
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, NamedTuple

import httpx2

from evals.cases import FOLDER, ROOT, load_cases
from evals.record import record
from sentinel.evidence.sources import LiveSource
from sentinel.remediation.catalogue import Action

REHEARSAL_SPEED = 50
SETTLE_SECONDS = 180  # how long to wait for a healthy system before giving up

# Run inside the repair service, which already holds the token. Sentinel asks for repairs this way.
_REPAIR = """
import os, sys, httpx2
headers = {"Authorization": "Bearer " + os.environ["OPS_TOKEN"]}
reply = httpx2.post(f"http://127.0.0.1:8200/actions/{sys.argv[1]}", headers=headers)
print(reply.raise_for_status().text)
"""


class Session(NamedTuple):
    id: str
    steps: list[tuple[str, str]]  # such as ("wait", "75") or ("reset", "")

    @property
    def cases(self) -> list[str]:
        return [value for step, value in self.steps if step == "case"]

    @property
    def minutes(self) -> int:
        return sum(int(value) for step, value in self.steps if step == "wait")


def load_sessions() -> list[Session]:
    rows = tomllib.loads((FOLDER / "cases.toml").read_text())["sessions"]
    return [
        Session(row["id"], [(s.partition(" ")[0], s.partition(" ")[2]) for s in row["steps"]])
        for row in rows
    ]


class Company:
    """One copy of the simulated company."""

    def __init__(self, project: str) -> None:
        self.project = project

    def start(self) -> None:
        """Start from nothing. Whatever an earlier run left under the same name is removed."""
        self.remove()
        self.compose("up", "--detach", "--wait")
        self.prometheus = self._client("prometheus", 9090)
        self.loki = self._client("loki", 3100)
        self.fault("reset")

    def remove(self) -> None:
        self.compose("down", "--volumes")

    def _client(self, service: str, port: int) -> httpx2.Client:
        """Docker chose a free port on this computer, so that copies never compete for one."""
        address = self.compose("port", service, str(port))
        return httpx2.Client(base_url=f"http://{address}", timeout=10)

    def compose(self, *arguments: str) -> str:
        files = ["-f", "compose.demo.yaml", "-f", "evals/compose.sessions.yaml"]
        result = subprocess.run(  # noqa: S603, because every argument is written in this file
            ["docker", "compose", "-p", self.project, *files, *arguments],  # noqa: S607
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=300,
        )
        if result.returncode:
            raise RuntimeError(f"{' '.join(arguments[:4])} failed: {result.stderr[-500:]}")
        return result.stdout.strip()

    def fault(self, *arguments: str) -> str:
        return self.compose("exec", "-T", "fault-injector", "fault", *arguments)

    def repair(self, action: Action) -> str:
        return self.compose("exec", "-T", "ops-control", "python", "-c", _REPAIR, action)

    def failing(self, conditions: list[dict[str, Any]]) -> list[str]:
        """Return the conditions that do not hold now. No data never counts as holding."""
        return [c["description"] for c in conditions if not self._holds(c)]

    def _holds(self, condition: dict[str, Any]) -> bool:
        loki = condition["source"] == "loki"
        client, path = (
            (self.loki, "/loki/api/v1/query") if loki else (self.prometheus, "/api/v1/query")
        )
        reply = client.get(path, params={"query": condition["query"]}).raise_for_status().json()
        found = reply["data"]["result"]
        if not found:
            return False
        value = float(found[0]["value"][1])
        return condition.get("above", float("-inf")) < value < condition.get("below", float("inf"))


def _conditions(name: str, key: str) -> list[dict[str, Any]]:
    return tomllib.loads((ROOT / f"scenarios/{name}.toml").read_text())[key]


def play(session: Session, company: Company, folder: Path, speed: int) -> None:
    def say(text: str) -> None:
        print(f"{datetime.now(UTC):%H:%M:%S} {session.id}: {text}", flush=True)

    company.start()
    say(f"started, {session.minutes / speed:.0f} minutes to go")
    baseline = _conditions("baseline", "conditions")
    active: str | None = None
    for step, value in session.steps:
        if step == "wait":
            time.sleep(int(value) * 60 / speed)
        elif step == "start":
            if speed == 1:
                _wait_until_healthy(company, baseline)
            company.fault("start", value)
            active = value
            say(f"{value} started")
        elif step == "case":
            path = folder / f"{value}.json"
            if not path.exists():  # a saved recording is never replaced
                source = LiveSource(company.prometheus, company.loki)
                record(source, datetime.now(UTC).replace(microsecond=0), path)
            # Whether the fault really showed is noted here, so that nobody has to open the case.
            expected = _conditions(active, "symptoms") if active else baseline
            say(f"{value} recorded, not as expected: {company.failing(expected) or 'nothing'}")
        elif step == "repair":
            say(f"repaired: {company.repair(Action(value or Action.RESUME_WORKER))}")
            active = None
        elif step == "reset":
            company.fault("reset")
            active = None
            say("reset")
        else:
            raise ValueError(f"There is no step called {step}.")
    company.remove()
    say("finished, and its copy of the company is removed")


def _wait_until_healthy(company: Company, baseline: list[dict[str, Any]]) -> None:
    """A fault that starts on a system that is not healthy would make a different case."""
    deadline = time.monotonic() + SETTLE_SECONDS
    while failing := company.failing(baseline):
        if time.monotonic() > deadline:
            raise RuntimeError(f"Not healthy before a fault: {failing}")
        time.sleep(5)


def play_all(sessions: list[Session], folder: Path, speed: int, copies: str) -> list[str]:
    """Return what went wrong. One session that fails does not stop the others."""
    with ThreadPoolExecutor(len(sessions)) as pool:
        running = {
            session.id: pool.submit(play, session, Company(f"{copies}-{session.id}"), folder, speed)
            for session in sessions
        }
    return [f"{name}: {error}" for name, run in running.items() if (error := run.exception())]


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m evals.sessions", description=__doc__)
    parser.add_argument("--rehearse", action="store_true", help="hurry, and save nothing")
    parser.add_argument("--copies", default="kookaburra", help="what the copies' names start with")
    options = parser.parse_args()
    if options.rehearse:
        with TemporaryDirectory() as folder:
            problems = play_all(load_sessions(), Path(folder), REHEARSAL_SPEED, options.copies)
    else:
        paths = {case.id: case.recording_path for case in load_cases()}
        left = [s for s in load_sessions() if not all(paths[case].exists() for case in s.cases)]
        if not left:
            sys.exit("Every session has been recorded already.")
        problems = play_all(left, FOLDER / "recordings", 1, options.copies)
    if problems:
        sys.exit("\n".join([*problems, "Its copy is still running, so that it can be examined."]))


if __name__ == "__main__":
    main()
