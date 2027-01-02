"""Settings of the bookings API that can be changed while it runs, as a deployment would.

They are kept in Redis. When nothing has been deployed there, the settings below apply. That is
also what a rollback returns to.
"""

import os
import signal
import time
from collections.abc import Callable
from threading import Event, Lock
from typing import cast

import structlog
from pydantic import BaseModel, Field, ValidationError
from redis import Redis, RedisError

SETTINGS = "parcels-api:settings"
RESTART = "parcels-api:restart"
READ_EVERY_SECONDS = 2.0

log = structlog.get_logger()


class ApiSettings(BaseModel):
    version: int = 7
    address_lookup_timeout_seconds: float = Field(default=3.0, gt=0)


class LiveSettings:
    """The settings in force. They are read again every two seconds, when someone asks."""

    def __init__(self, redis: Redis, clock: Callable[[], float] = time.monotonic) -> None:
        self._redis = redis
        self._clock = clock
        self._lock = Lock()  # requests are handled by several threads
        self._settings = ApiSettings()
        self._read_at = float("-inf")

    def current(self) -> ApiSettings:
        with self._lock:
            if self._clock() - self._read_at >= READ_EVERY_SECONDS:
                self._read_at = self._clock()
                self._read()
            return self._settings

    def _read(self) -> None:
        """If they cannot be read, the last ones stay in force."""
        try:
            raw = cast(str | None, self._redis.get(SETTINGS))
            new = ApiSettings.model_validate_json(raw) if raw else ApiSettings()
        except RedisError:
            return
        except ValidationError:
            log.error("configuration_refused")
            return
        if new != self._settings:
            old = self._settings.model_dump()
            changes = {k: f"{old[k]} -> {v}" for k, v in new.model_dump().items() if v != old[k]}
            log.info("configuration_changed", **changes)
            self._settings = new


def stop_this_process() -> None:
    """Docker's restart policy starts it again. No part of the company may control Docker."""
    os.kill(os.getpid(), signal.SIGTERM)


def watch_for_restart(
    redis: Redis,
    stop: Event,
    restart: Callable[[], None] = stop_this_process,
    wait_seconds: float = 1,
) -> None:
    """Stop the process when asked to. The request is removed first, so it is obeyed once."""
    while not stop.wait(wait_seconds):
        try:
            asked = redis.getdel(RESTART) is not None
        except RedisError:
            continue
        if asked:
            log.warning("restart_requested")
            restart()
            return
