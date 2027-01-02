import pytest
from fastapi.testclient import TestClient
from redis import Redis

from kookaburra.messages import PAUSED, QUEUE
from kookaburra.ops_control import create_app
from kookaburra.settings import RESTART, SETTINGS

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


def count_keys(redis: Redis) -> int:
    return redis.dbsize()  # pyright: ignore[reportUnknownMemberType]


def test_a_restart_is_only_asked_for_and_counts_once_the_api_has_taken_the_request(
    redis: Redis,
) -> None:
    left: list[int] = []

    def api_takes_it(seconds: float) -> None:
        left.append(redis.ttl(RESTART))
        assert count_keys(redis) == 1
        assert seconds < left[0]  # or the request could end by itself and look as if it was taken
        redis.getdel(RESTART)

    app = create_app(redis, TOKEN, wait=api_takes_it)
    client = TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})
    result = client.post("/actions/restart_api").json()
    assert result == {"action": "restart_api", "changed": True}
    assert 0 < left[0] <= 30


def test_a_restart_that_nobody_took_is_withdrawn_and_refused(redis: Redis) -> None:
    app = create_app(redis, TOKEN, wait=lambda _: None)
    client = TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})
    response = client.post("/actions/restart_api")
    assert response.status_code == 409
    assert count_keys(redis) == 0  # so that it cannot happen later, when nobody expects it


def test_rolling_back_removes_the_deployed_settings_and_nothing_else(
    client: TestClient, redis: Redis
) -> None:
    redis.set(SETTINGS, "{}")
    redis.set(PAUSED, "1")
    path = "/actions/roll_back_configuration"
    assert client.post(path).json() == {"action": "roll_back_configuration", "changed": True}
    assert client.post(path).json() == {"action": "roll_back_configuration", "changed": False}
    assert (count_keys(redis), redis.exists(PAUSED)) == (1, 1)


@pytest.mark.parametrize("path", ["resume_worker", "restart_api", "roll_back_configuration"])
def test_every_action_needs_the_token(redis: Redis, path: str) -> None:
    redis.set(PAUSED, "1")
    redis.set(SETTINGS, "{}")
    assert TestClient(create_app(redis, TOKEN)).post(f"/actions/{path}").status_code == 401
    assert redis.exists(PAUSED, SETTINGS, RESTART) == 2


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
