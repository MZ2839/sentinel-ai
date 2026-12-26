"""Starts each fault in the running stack and checks it from the outside, as an investigator would.

Start the stack first (see README.md). These tests reset any fault that is active.
"""

import json
import re
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path

import httpx2
import pytest

from scenario_files import Condition, Scenario, load_baseline, load_scenarios

ROOT = Path(__file__).parents[3]
PROMETHEUS = "http://127.0.0.1:9090"
LOKI = "http://127.0.0.1:3100"
# Docker waits up to a minute between restarts, and the queries look back 30 seconds.
TIMEOUT_SECONDS = 120

BASELINE = load_baseline()
SCENARIOS = load_scenarios()


INJECTOR = ["docker", "compose", "-f", "compose.demo.yaml", "exec", "-T", "fault-injector"]
ON_TELEMETRY_NETWORK = ["docker", "run", "--rm", "--network", "kookaburra-telemetry"]


def fault(*arguments: str) -> None:
    subprocess.run(
        [*INJECTOR, "fault", *arguments],
        cwd=ROOT,
        check=True,
        capture_output=True,
        timeout=60,
    )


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


def test_the_telemetry_network_cannot_reach_the_controls() -> None:
    """Connects from where the investigator will run, including through the host."""
    targets = [
        ("prometheus", 9090),
        ("loki", 3100),
        ("fault-injector", 8900),
        ("host.docker.internal", 8900),
        ("parcels-redis", 6379),
        ("host.docker.internal", 6379),
    ]
    script = f"""
import json, socket
def reachable(target):
    try:
        socket.create_connection(target, timeout=2).close()
        return True
    except OSError:
        return False
print(json.dumps([reachable(tuple(t)) for t in {json.dumps(targets)}]))
"""
    result = subprocess.run(
        [*ON_TELEMETRY_NETWORK, "kookaburra-parcels", "python", "-c", script],
        check=True,
        capture_output=True,
        text=True,
        timeout=60,
    )
    # The first two prove that the check itself works.
    assert json.loads(result.stdout) == [True, True, False, False, False, False]
