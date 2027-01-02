import pytest
from fakeredis import FakeRedis
from httpx2 import Client

from kookaburra.faults import FaultInjector
from scenario_files import Condition, load_baseline, load_scenarios

SCENARIOS = load_scenarios()


def test_every_fault_has_a_scenario() -> None:
    assert {s.id for s in SCENARIOS} == set(
        FaultInjector(FakeRedis(), Client(), Client()).fault_ids
    )


def test_every_condition_has_a_limit() -> None:
    conditions = load_baseline() + [c for s in SCENARIOS for c in s.symptoms]
    assert all(c.above is not None or c.below is not None for c in conditions)


def test_tickets_do_not_name_the_cause() -> None:
    """The investigator reads the ticket, so it must describe only what a user would notice."""
    giveaways = (
        *("worker", "queue", "paus", "crash", "message", "surge", "traffic", "redis", "kp-"),
        *("database", "connection", "address", "supplier", "setting", "config", "timeout"),
    )
    for scenario in SCENARIOS:
        ticket = f"{scenario.ticket.title} {scenario.ticket.description}".lower()
        assert not [word for word in giveaways if word in ticket], scenario.id


@pytest.mark.parametrize(("value", "holds"), [(None, False), (1, False), (2, True), (3, False)])
def test_condition_limits(value: float | None, holds: bool) -> None:
    condition = Condition(description="", source="loki", query="", above=1, below=3)
    assert condition.holds(value) is holds
