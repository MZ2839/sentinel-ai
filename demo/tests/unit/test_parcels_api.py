import json
from collections.abc import Iterator
from typing import cast
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from redis import Redis, RedisError

from kookaburra.messages import QUEUE
from kookaburra.parcels_api import Booking, Parcel, create_app

BOOKING = {"recipient_email": "amelia@example.com", "suburb": "Fremantle"}


class MemoryStore:
    def __init__(self) -> None:
        self.parcels: dict[UUID, Parcel] = {}

    def open(self) -> None: ...
    def close(self) -> None: ...

    def add(self, parcel_id: UUID, booking: Booking) -> None:
        self.parcels[parcel_id] = Parcel(id=parcel_id, suburb=booking.suburb)

    def get(self, parcel_id: UUID) -> Parcel | None:
        return self.parcels.get(parcel_id)


@pytest.fixture
def client(redis: Redis) -> Iterator[TestClient]:
    with TestClient(create_app(MemoryStore(), redis), raise_server_exceptions=False) as client:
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
