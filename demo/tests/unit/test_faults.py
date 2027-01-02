import json
import time
from collections.abc import Iterator
from threading import Event
from typing import cast

import pytest
from fastapi.testclient import TestClient
from httpx2 import Client, MockTransport, ReadError, Request, Response
from redis import Redis

from kookaburra.faults import FaultActiveError, FaultInjector, UnknownFaultError, create_app
from kookaburra.messages import IN_FLIGHT, PAUSED, QUEUE
from kookaburra.settings import RESTART, SETTINGS, ApiSettings


class FakeApi:
    """Has five database connections, and loses one for each list, as the real one does.

    It also hangs up after an unexpected error, so the next request on that connection fails.
    """

    def __init__(self) -> None:
        self.booked = Event()  # set when surge traffic arrives
        self.lost = 0
        self.hung_up = False

    def __call__(self, request: Request) -> Response:
        if self.hung_up:
            self.hung_up = False
            raise ReadError("Connection reset by peer")
        if request.method == "POST":
            self.booked.set()
            return Response(503)
        if self.lost == 5:
            return Response(503)
        if request.url.path.startswith("/manifests/"):
            self.lost += 1
            self.hung_up = request.headers["Connection"] != "close"
            return Response(500)
        return Response(404)


class FakeAddressLookup:
    def __init__(self) -> None:
        self.longest = 0.0

    def __call__(self, request: Request) -> Response:
        assert (request.method, request.url.path) == ("PUT", "/delay")
        self.longest = json.loads(request.content)["longest"]
        return Response(200)


@pytest.fixture
def api() -> FakeApi:
    return FakeApi()


@pytest.fixture
def lookup() -> FakeAddressLookup:
    return FakeAddressLookup()


@pytest.fixture
def clients(api: FakeApi, lookup: FakeAddressLookup) -> Iterator[tuple[Client, Client]]:
    with (
        Client(base_url="http://api", transport=MockTransport(api)) as first,
        Client(base_url="http://lookup", transport=MockTransport(lookup)) as second,
    ):
        yield first, second


@pytest.fixture
def injector(redis: Redis, clients: tuple[Client, Client]) -> Iterator[FaultInjector]:
    injector = FaultInjector(redis, *clients)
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


@pytest.mark.parametrize("fault_id", ["kp-q1", "kp-q2", "kp-q3", "kp-a1", "kp-a2", "kp-a3"])
def test_reset_undoes_every_fault(
    redis: Redis, injector: FaultInjector, lookup: FakeAddressLookup, fault_id: str
) -> None:
    injector.start(fault_id)
    injector.reset()
    injector.reset()  # harmless when nothing is active
    assert injector.active is None
    assert redis.exists(PAUSED, QUEUE, IN_FLIGHT, SETTINGS) == 0
    assert lookup.longest < 0.1
    assert redis.exists(RESTART) == (fault_id == "kp-a1")  # only this one needs a restart


def test_using_up_the_connections_stops_when_none_is_left(
    injector: FaultInjector, api: FakeApi
) -> None:
    injector.start("kp-a1")
    assert api.lost == 5


def test_the_address_lookup_becomes_slower_than_the_api_waits(
    injector: FaultInjector, lookup: FakeAddressLookup
) -> None:
    injector.start("kp-a2")
    assert lookup.longest > ApiSettings().address_lookup_timeout_seconds


def test_the_wrong_setting_is_one_that_the_api_accepts(
    redis: Redis, injector: FaultInjector
) -> None:
    injector.start("kp-a3")
    deployed = ApiSettings.model_validate_json(cast(str, redis.get(SETTINGS)))
    assert deployed.version > ApiSettings().version
    assert deployed.address_lookup_timeout_seconds < 0.005  # quicker than any real answer


def test_reset_repairs_an_api_that_was_broken_before_this_service_started(
    redis: Redis, injector: FaultInjector, api: FakeApi
) -> None:
    api.lost = 5
    injector.reset()
    assert redis.exists(RESTART) == 1


def test_reset_stops_the_surge(injector: FaultInjector, api: FakeApi) -> None:
    injector.start("kp-q3")
    assert api.booked.wait(timeout=5)
    injector.reset()
    api.booked.clear()
    assert not api.booked.wait(timeout=0.5)  # about nine bookings would have arrived


def test_a_forgotten_fault_ends_by_itself(redis: Redis, clients: tuple[Client, Client]) -> None:
    injector = FaultInjector(redis, *clients, max_seconds=0.05)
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
