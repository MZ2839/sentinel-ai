from threading import Event

import pytest
from redis import Redis, RedisError

from kookaburra.settings import RESTART, SETTINGS, ApiSettings, LiveSettings, watch_for_restart


class Clock:
    def __init__(self) -> None:
        self.seconds = 0.0

    def __call__(self) -> float:
        return self.seconds


NEW = ApiSettings(version=8, address_lookup_timeout_seconds=0.5)


def test_a_change_is_noticed_and_logged_and_can_be_rolled_back(
    redis: Redis, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = Clock()
    settings = LiveSettings(redis, clock)
    assert settings.current() == ApiSettings()
    assert capsys.readouterr().out == ""  # nothing changed, so there is nothing to say

    redis.set(SETTINGS, NEW.model_dump_json())
    assert settings.current() == ApiSettings()  # read again only every two seconds
    clock.seconds = 2
    assert settings.current() == NEW
    output = capsys.readouterr().out
    assert "configuration_changed" in output
    assert "3.0 -> 0.5" in output
    assert "7 -> 8" in output

    redis.delete(SETTINGS)
    clock.seconds = 4
    assert settings.current() == ApiSettings()
    assert "0.5 -> 3.0" in capsys.readouterr().out


@pytest.mark.parametrize(
    "bad", ["not JSON", '{"address_lookup_timeout_seconds": -1}', '{"version": "x"}']
)
def test_settings_that_cannot_be_used_are_refused(redis: Redis, bad: str) -> None:
    clock = Clock()
    settings = LiveSettings(redis, clock)
    redis.set(SETTINGS, NEW.model_dump_json())
    assert settings.current() == NEW
    redis.set(SETTINGS, bad)
    clock.seconds = 2
    assert settings.current() == NEW


def test_without_redis_the_last_settings_stay(
    redis: Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = Clock()
    settings = LiveSettings(redis, clock)
    redis.set(SETTINGS, NEW.model_dump_json())
    assert settings.current() == NEW

    def fail(_: str) -> None:
        raise RedisError

    monkeypatch.setattr(redis, "get", fail)
    clock.seconds = 2
    assert settings.current() == NEW


def test_a_restart_is_obeyed_once(redis: Redis) -> None:
    restarts: list[str] = []
    stop = Event()
    redis.set(RESTART, "1")
    watch_for_restart(redis, stop, lambda: restarts.append("restarted"), wait_seconds=0)
    assert restarts == ["restarted"]
    assert redis.exists(RESTART) == 0  # or the new process would stop again


def test_it_keeps_watching_while_redis_is_away(
    redis: Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    answers: list[str | None] = [None, "1"]

    def getdel(_: str) -> str | None:
        if len(answers) == 2:
            answers.pop(0)
            raise RedisError
        return answers.pop(0)

    monkeypatch.setattr(redis, "getdel", getdel)
    restarts: list[str] = []
    watch_for_restart(redis, Event(), lambda: restarts.append("restarted"), wait_seconds=0)
    assert restarts == ["restarted"]
