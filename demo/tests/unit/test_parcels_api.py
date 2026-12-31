import json
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from typing import cast
from uuid import UUID, uuid4

import httpx2
import pytest
from fastapi.testclient import TestClient
from psycopg_pool import PoolTimeout
from redis import Redis, RedisError

from kookaburra.messages import QUEUE
from kookaburra.parcels_api import AddressBook, Booking, Manifest, Parcel, create_app

BOOKING = {"recipient_email": "amelia@example.com", "suburb": "Fremantle"}


class MemoryStore:
    def __init__(self) -> None:
        self.parcels: dict[UUID, Parcel] = {}
        self.busy = False

    def open(self) -> None: ...
    def close(self) -> None: ...

    def add(self, parcel_id: UUID, booking: Booking) -> None:
        if self.busy:
            raise PoolTimeout
        self.parcels[parcel_id] = Parcel(id=parcel_id, suburb=booking.suburb)

    def get(self, parcel_id: UUID) -> Parcel | None:
        return self.parcels.get(parcel_id)

    def manifest(self, suburb: str) -> Manifest:
        return Manifest(suburb=suburb, parcels=1, oldest_booking=datetime(2026, 1, 1, tzinfo=UTC))

    def connections_in_use(self) -> int:
        return 5 if self.busy else 0


@pytest.fixture
def store() -> MemoryStore:
    return MemoryStore()


@pytest.fixture
def lookups() -> list[httpx2.Request]:
    return []


Answer = Callable[[httpx2.Request], httpx2.Response]


def start(store: MemoryStore, redis: Redis, answer: Answer) -> TestClient:
    company = httpx2.Client(base_url="http://lookup", transport=httpx2.MockTransport(answer))
    app = create_app(store, redis, AddressBook(company, lambda: 1.5))
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def client(store: MemoryStore, redis: Redis, lookups: list[httpx2.Request]) -> Iterator[TestClient]:
    def answer(request: httpx2.Request) -> httpx2.Response:
        lookups.append(request)
        return httpx2.Response(200, json={})

    with start(store, redis, answer) as client:
        yield client


def test_booking_queues_a_notification(client: TestClient, redis: Redis) -> None:
    response = client.post("/parcels", json=BOOKING)
    assert response.status_code == 201
    message = json.loads(cast(list[str], redis.lrange(QUEUE, 0, -1))[0])
    assert message["parcel_id"] == response.json()["id"]
    assert message["recipient_email"] == "amelia@example.com"
    assert client.get(f"/parcels/{message['parcel_id']}").json()["suburb"] == "Fremantle"


def test_bad_bookings_queue_nothing(client: TestClient, redis: Redis) -> None:
    response = client.post("/parcels", json=BOOKING | {"recipient_email": "not an email"})
    assert response.status_code == 422
    assert redis.llen(QUEUE) == 0


def test_metrics_group_requests_by_route(client: TestClient) -> None:
    parcel_id = uuid4()
    assert client.get(f"/parcels/{parcel_id}").status_code == 404
    metrics = client.get("/metrics").text
    assert 'route="/parcels/{parcel_id}",status="404"' in metrics
    assert str(parcel_id) not in metrics


def test_queue_depth_is_unknown_when_redis_is_down(
    client: TestClient, redis: Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    client.post("/parcels", json=BOOKING)
    assert "notification_queue_depth 1.0" in client.get("/metrics").text

    def fail(_: str) -> int:
        raise RedisError

    monkeypatch.setattr(redis, "llen", fail)
    assert "notification_queue_depth NaN" in client.get("/metrics").text


def test_the_address_is_checked_with_the_time_limit_from_the_settings(
    client: TestClient, lookups: list[httpx2.Request]
) -> None:
    client.post("/parcels", json=BOOKING | {"suburb": "a/../b?c"})
    assert lookups[0].url.raw_path == b"/suburbs/a%2F..%2Fb%3Fc"  # it cannot change the address
    assert lookups[0].extensions["timeout"]["read"] == 1.5


@pytest.mark.parametrize(
    ("problem", "event"),
    [
        (httpx2.ReadTimeout("slow"), "address_lookup_timeout"),
        (httpx2.ConnectError("gone"), "address_lookup_failed"),
        (None, "address_lookup_failed"),  # an answer that says it failed
    ],
)
def test_without_an_address_check_nothing_is_booked(
    store: MemoryStore,
    redis: Redis,
    capsys: pytest.CaptureFixture[str],
    problem: Exception | None,
    event: str,
) -> None:
    def answer(_: httpx2.Request) -> httpx2.Response:
        if problem:
            raise problem
        return httpx2.Response(500)

    with start(store, redis, answer) as client:
        assert client.post("/parcels", json=BOOKING).status_code == 503
        assert "address_lookup_seconds_count" in client.get("/metrics").text
    assert (store.parcels, redis.llen(QUEUE)) == ({}, 0)
    assert event in capsys.readouterr().out


def test_waiting_too_long_for_a_connection_is_counted_and_logged(
    client: TestClient, store: MemoryStore, redis: Redis, capsys: pytest.CaptureFixture[str]
) -> None:
    store.busy = True
    assert client.post("/parcels", json=BOOKING).status_code == 503
    assert redis.llen(QUEUE) == 0
    assert "database_connection_timeout" in capsys.readouterr().out
    metrics = client.get("/metrics").text
    assert "database_connections_in_use 5.0" in metrics
    assert "database_connections_limit 5.0" in metrics
