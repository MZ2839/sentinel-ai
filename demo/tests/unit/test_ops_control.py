import pytest
from fastapi.testclient import TestClient
from redis import Redis

from kookaburra.messages import PAUSED, QUEUE
from kookaburra.ops_control import create_app

TOKEN = "t" * 32
RESUME = "/actions/resume_worker"


@pytest.fixture
def client(redis: Redis) -> TestClient:
    return TestClient(create_app(redis, TOKEN), headers={"Authorization": f"Bearer {TOKEN}"})


def test_resuming_clears_the_pause_and_nothing_else(client: TestClient, redis: Redis) -> None:
    redis.set(PAUSED, "1")
    redis.lpush(QUEUE, "waiting")
    assert client.post(RESUME).json() == {"action": "resume_worker", "changed": True}
    assert redis.exists(PAUSED) == 0
    assert redis.llen(QUEUE) == 1


def test_repeating_an_action_is_harmless_and_says_so(client: TestClient, redis: Redis) -> None:
    redis.set(PAUSED, "1")
    assert [client.post(RESUME).json()["changed"] for _ in range(2)] == [True, False]


@pytest.mark.parametrize("header", ["", "Bearer", "Bearer wrong", f"Basic {TOKEN}", "Bearer é"])
def test_a_wrong_token_changes_nothing(redis: Redis, header: str) -> None:
    redis.set(PAUSED, "1")
    client = TestClient(create_app(redis, TOKEN))
    assert client.post(RESUME, headers={b"Authorization": header.encode()}).status_code == 401
    assert client.post(RESUME).status_code == 401
    assert redis.exists(PAUSED) == 1


@pytest.mark.parametrize("path", ["/actions/pause_worker", "/actions/rm -rf", "/actions"])
def test_actions_that_are_not_on_the_list_do_not_exist(client: TestClient, path: str) -> None:
    assert client.post(path).status_code == 404


@pytest.mark.parametrize("token", ["", "short"])
def test_it_will_not_start_without_a_proper_token(redis: Redis, token: str) -> None:
    with pytest.raises(ValueError, match="at least 32"):
        create_app(redis, token)


def test_health_needs_no_token(redis: Redis) -> None:
    assert TestClient(create_app(redis, TOKEN)).get("/health").status_code == 200
