import time
from collections.abc import Iterator
from threading import Event

import pytest
from fastapi.testclient import TestClient
from httpx2 import Client, MockTransport, Request, Response
from redis import Redis

from kookaburra.faults import FaultActiveError, FaultInjector, UnknownFaultError, create_app
from kookaburra.messages import IN_FLIGHT, PAUSED, QUEUE


@pytest.fixture
def booked() -> Event:
    """Set when surge traffic reaches the API."""
    return Event()


@pytest.fixture
def client(booked: Event) -> Iterator[Client]:
    def handle(_: Request) -> Response:
        booked.set()
        return Response(503)

    with Client(base_url="http://api", transport=MockTransport(handle)) as client:
        yield client


@pytest.fixture
def injector(redis: Redis, client: Client) -> Iterator[FaultInjector]:
    injector = FaultInjector(redis, client)
    yield injector
    injector.reset()


def test_only_one_fault_at_a_time(injector: FaultInjector) -> None:
    injector.start("kp-q1")
    with pytest.raises(FaultActiveError, match="kp-q1"):
        injector.start("kp-q2")


def test_unknown_faults_are_refused(injector: FaultInjector) -> None:
    with pytest.raises(UnknownFaultError):
        injector.start("rm -rf /")
    assert injector.active is None


@pytest.mark.parametrize("fault_id", ["kp-q1", "kp-q2", "kp-q3"])
def test_reset_undoes_every_fault(redis: Redis, injector: FaultInjector, fault_id: str) -> None:
    injector.start(fault_id)
    injector.reset()
    injector.reset()  # harmless when nothing is active
    assert injector.active is None
    assert redis.exists(PAUSED, QUEUE, IN_FLIGHT) == 0


def test_reset_stops_the_surge(injector: FaultInjector, booked: Event) -> None:
    injector.start("kp-q3")
    assert booked.wait(timeout=5)
    injector.reset()
    booked.clear()
    assert not booked.wait(timeout=0.5)  # about nine bookings would have arrived


def test_a_forgotten_fault_ends_by_itself(redis: Redis, client: Client) -> None:
    injector = FaultInjector(redis, client, max_seconds=0.05)
    injector.start("kp-q1")
    deadline = time.monotonic() + 5
    while injector.active and time.monotonic() < deadline:
        time.sleep(0.01)
    assert injector.active is None
    assert redis.exists(PAUSED) == 0


def test_http_api(redis: Redis, injector: FaultInjector) -> None:
    redis.set(PAUSED, "1")  # left over from an earlier run
    with TestClient(create_app(injector)) as api:
        assert redis.exists(PAUSED) == 0
        assert api.post("/faults/nonsense/start").status_code == 404
        assert api.post("/faults/kp-q1/start").status_code == 200
        assert api.post("/faults/kp-q2/start").status_code == 409
        assert api.get("/faults").json()["active"]["fault_id"] == "kp-q1"
        assert api.post("/reset").status_code == 200
        assert api.get("/faults").json()["active"] is None
