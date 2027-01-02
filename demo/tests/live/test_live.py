"""Starts each fault in the running stack and checks it from the outside, as an investigator would.

Start the stack first (see README.md). These tests reset any fault that is active.

KOOKABURRA_PROJECT names another copy of the company to test, started with the Compose files that
evals/sessions.py uses. Several copies can then be tested at the same time.
"""

import json
import os
import re
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path
from typing import cast

import httpx2
import pytest

from scenario_files import Condition, Scenario, load_baseline, load_scenarios

ROOT = Path(__file__).parents[3]
PROJECT = os.environ.get("KOOKABURRA_PROJECT", "kookaburra")
COMPOSE = ["docker", "compose", "-f", "compose.demo.yaml", "-p", PROJECT]
# Docker waits up to a minute between restarts, and the queries look back 30 seconds.
TIMEOUT_SECONDS = 120

BASELINE = load_baseline()
SCENARIOS = load_scenarios()


def address(service: str, port: int) -> str:
    """Where Docker published this port on this computer."""
    command = [*COMPOSE, "port", service, str(port)]
    result = subprocess.run(
        command, cwd=ROOT, check=True, capture_output=True, text=True, timeout=60
    )
    return f"http://{result.stdout.strip()}"


PROMETHEUS = address("prometheus", 9090)
LOKI = address("loki", 3100)


def run_python(network: str, script: str) -> object:
    """Run a script in a new container on one network, and return the JSON that it prints."""
    # --env-file supplies the operations token without showing it in the process list.
    container = ["docker", "run", "--rm", "--network", network, "--env-file", ".env"]
    result = subprocess.run(
        [*container, "kookaburra-parcels", "python", "-c", script],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
        timeout=60,
    )
    return json.loads(result.stdout)


def repair(action: str) -> object:
    """Ask for a repair from the network where Sentinel's worker will run."""
    return run_python(
        f"{PROJECT}-control",
        f"""
import os, httpx2
headers = {{"Authorization": "Bearer " + os.environ["DEMO_OPS_TOKEN"]}}
print(httpx2.post("http://ops-control:8200/actions/{action}", headers=headers, timeout=20).text)
""",
    )


def reachable(network: str, targets: list[tuple[str, int]]) -> list[tuple[str, int]]:
    """Return the targets that accept a connection from a container on this network."""
    result = run_python(
        network,
        f"""
import json, socket
from concurrent.futures import ThreadPoolExecutor
def connects(target):
    try:
        socket.create_connection(tuple(target), timeout=3).close()
        return True
    except OSError:
        return False
with ThreadPoolExecutor() as pool:
    print(json.dumps(list(pool.map(connects, {json.dumps(targets)}))))
""",
    )
    return [
        target
        for target, connected in zip(targets, cast(list[bool], result), strict=True)
        if connected
    ]


def compose(*arguments: str) -> None:
    subprocess.run([*COMPOSE, *arguments], cwd=ROOT, check=True, capture_output=True, timeout=60)


def fault(*arguments: str) -> None:
    compose("exec", "-T", "fault-injector", "fault", *arguments)


def measure(condition: Condition) -> float | None:
    url = {
        "prometheus": f"{PROMETHEUS}/api/v1/query",
        "loki": f"{LOKI}/loki/api/v1/query",
    }[condition.source]
    response = httpx2.get(url, params={"query": condition.query}, timeout=10).raise_for_status()
    result = response.json()["data"]["result"]
    return float(result[0]["value"][1]) if result else None


def unmet(conditions: list[Condition]) -> list[str]:
    values = [(condition, measure(condition)) for condition in conditions]
    return [f"{c.description} (measured {value})" for c, value in values if not c.holds(value)]


def wait_for(conditions: list[Condition]) -> None:
    deadline = time.monotonic() + TIMEOUT_SECONDS
    while problems := unmet(conditions):
        if time.monotonic() > deadline:
            pytest.fail(f"Still not true after {TIMEOUT_SECONDS} s: {'; '.join(problems)}")
        time.sleep(2)


@pytest.fixture(scope="module", autouse=True)
def always_reset() -> Iterator[None]:
    fault("reset")
    yield
    fault("reset")


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda s: s.id)
def test_fault_appears_is_distinct_and_resets(scenario: Scenario) -> None:
    wait_for(BASELINE)
    fault("start", scenario.id)
    wait_for(scenario.symptoms)

    # Users see the same thing each time, so only the evidence can separate the causes.
    lookalikes = [s.id for s in SCENARIOS if s.id != scenario.id and not unmet(s.symptoms)]
    assert lookalikes == []

    fault("reset")
    wait_for(BASELINE)


@pytest.mark.parametrize(
    ("fault_id", "action", "changes_again"),
    [
        ("kp-q1", "resume_worker", False),
        ("kp-a1", "restart_api", True),
        ("kp-a3", "roll_back_configuration", False),
    ],
)
def test_a_repair_works(fault_id: str, action: str, changes_again: bool) -> None:
    """Judged only by measurements. The fault itself is not reset until after."""
    wait_for(BASELINE)
    fault("start", fault_id)
    wait_for(next(s for s in SCENARIOS if s.id == fault_id).symptoms)

    assert repair(action) == {"action": action, "changed": True}
    wait_for(BASELINE)
    assert repair(action) == {"action": action, "changed": changes_again}
    fault("reset")


def test_a_restart_that_the_api_cannot_take_is_refused_and_withdrawn() -> None:
    wait_for(BASELINE)
    compose("stop", "parcels-api")
    try:
        refusal = {"detail": "The API did not take the request. Nothing was restarted."}
        assert repair("restart_api") == refusal
    finally:
        compose("start", "parcels-api")
    wait_for(BASELINE)  # a request left behind would have stopped the API again by now


def test_telemetry_never_mentions_the_simulation() -> None:
    """Runs last, so it covers everything recorded while the faults above were active."""
    forbidden = r"kp-|fault|inject|scenario|simulat"
    client = httpx2.Client(timeout=10)

    def matching_logs(pattern: str) -> list[object]:
        query = f'sum(count_over_time({{service=~".+"}} |~ "(?i){pattern}" [1h]))'
        response = client.get(f"{LOKI}/loki/api/v1/query", params={"query": query})
        return response.raise_for_status().json()["data"]["result"]

    assert matching_logs("HEARTBEAT") != []  # proves that the search can find something
    assert matching_logs(forbidden) == []

    for path, params in {
        "series": {"match[]": '{__name__=~".+"}'},
        "metadata": {},
        "targets": {},
        "status/config": {},
    }.items():
        response = client.get(f"{PROMETHEUS}/api/v1/{path}", params=params).raise_for_status()
        assert len(response.json()["data"]) > 0
        assert re.findall(forbidden, response.text, re.IGNORECASE) == [], path


SENSITIVE = [
    ("fault-injector", 8900),
    ("host.docker.internal", 8900),
    ("address-lookup", 8300),
    ("parcels-redis", 6379),
    ("host.docker.internal", 6379),
]
OPERATIONS = [("ops-control", 8200), ("host.docker.internal", 8200)]


# The expected targets also prove that the check itself works.
@pytest.mark.parametrize(
    ("network", "expected"),
    [
        ("telemetry", [("prometheus", 9090), ("loki", 3100)]),
        ("control", [("ops-control", 8200)]),
    ],
)
def test_sentinels_networks_reach_only_what_they_should(
    network: str, expected: list[tuple[str, int]]
) -> None:
    """Connects from where Sentinel will run, including through the host."""
    targets = [("prometheus", 9090), ("loki", 3100), *OPERATIONS, *SENSITIVE]
    assert reachable(f"{PROJECT}-{network}", targets) == expected
