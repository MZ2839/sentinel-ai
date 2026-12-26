import json

import pytest
from redis import Redis

from kookaburra.messages import IN_FLIGHT, PAUSED, QUEUE, new_message
from kookaburra.notifier import Notifier


@pytest.fixture
def sent() -> list[str]:
    return []


@pytest.fixture
def notifier(redis: Redis, sent: list[str]) -> Notifier:
    return Notifier(redis, send=sent.append)


def test_messages_are_sent_oldest_first(redis: Redis, notifier: Notifier, sent: list[str]) -> None:
    redis.lpush(QUEUE, new_message("1", recipient_email="first@example.com"))
    redis.lpush(QUEUE, new_message("2", recipient_email="second@example.com"))
    notifier.step()
    notifier.step()
    assert sent == ["first@example.com", "second@example.com"]
    assert redis.exists(QUEUE, IN_FLIGHT) == 0


def test_a_paused_worker_leaves_the_queue_alone(
    redis: Redis, notifier: Notifier, sent: list[str]
) -> None:
    redis.set(PAUSED, "1")
    redis.lpush(QUEUE, new_message("1", recipient_email="a@example.com"))
    notifier.step(wait_seconds=0)
    assert sent == []
    assert redis.llen(QUEUE) == 1

    redis.delete(PAUSED)
    notifier.step()
    assert sent == ["a@example.com"]


def test_a_malformed_message_crashes_every_restart(redis: Redis, sent: list[str]) -> None:
    bad = new_message("1", recipient_phone="+61 2 5550 0199")
    redis.lpush(QUEUE, bad)
    redis.lpush(QUEUE, new_message("2", recipient_email="waiting@example.com"))
    for _ in range(3):
        restarted = Notifier(redis, send=sent.append)
        restarted.recover()
        with pytest.raises(KeyError, match="recipient_email"):
            restarted.step()
    assert sent == []
    assert redis.lrange(IN_FLIGHT, 0, -1) == [bad]


def test_a_failed_send_is_not_lost(redis: Redis, sent: list[str]) -> None:
    def fail(_: str) -> None:
        raise ConnectionError

    redis.lpush(QUEUE, new_message("1", recipient_email="a@example.com"))
    with pytest.raises(ConnectionError):
        Notifier(redis, send=fail).step()

    restarted = Notifier(redis, send=sent.append)
    restarted.recover()
    restarted.step()
    assert sent == ["a@example.com"]


def test_messages_can_be_identified() -> None:
    first, second = (json.loads(new_message("1")) for _ in range(2))
    assert first["message_id"] != second["message_id"]
