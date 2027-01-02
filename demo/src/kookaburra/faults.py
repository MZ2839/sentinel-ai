"""The fault injector. It breaks the demo company on request and puts it back.

Nothing here may reach the investigator. This service is not scraped by Prometheus, its logs
are not sent to Loki, and it only accepts requests from inside its own container, through the
`fault` command. Fault IDs are meaningless codes, so one that leaked would give nothing away.
`scenarios/` says what each one means.

Every fault is bounded: only one runs at a time, and it ends by itself after 30 minutes.
"""

import os
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from threading import Event, Lock, Thread, Timer
from typing import NamedTuple
from urllib.parse import quote
from uuid import uuid4

import httpx2
import structlog
import uvicorn
from fastapi import FastAPI, HTTPException
from redis import Redis

from kookaburra.address_lookup import NORMAL, Delay
from kookaburra.logs import configure_logging
from kookaburra.messages import IN_FLIGHT, PAUSED, QUEUE, connect, new_message
from kookaburra.settings import RESTART, SETTINGS, ApiSettings
from kookaburra.traffic import send_traffic

PORT = 8900
MAX_FAULT_SECONDS = 30 * 60
# With the normal 2 a second, this is about twice what the worker can send.
SURGE_BOOKINGS_PER_SECOND = 20
# The bookings API waits 3 seconds, so most answers come too late and a few are only slow.
SLOW_ANSWERS = Delay(shortest=1.5, longest=8)
# Three milliseconds, by someone who thought that the setting was in thousandths of a second.
WRONG_SETTINGS = ApiSettings(version=8, address_lookup_timeout_seconds=0.003)
# Nobody has ever booked a parcel there, so every list for it fails.
SUBURB_WITHOUT_PARCELS = "Marble Bar"

log = structlog.get_logger()


class UnknownFaultError(Exception):
    pass


class FaultActiveError(Exception):
    pass


class ActiveFault(NamedTuple):
    fault_id: str
    started_at: datetime


class FaultInjector:
    def __init__(
        self,
        redis: Redis,
        client: httpx2.Client,
        address_lookup: httpx2.Client,
        max_seconds: float = MAX_FAULT_SECONDS,
    ) -> None:
        self._redis = redis
        self._client = client
        self._address_lookup = address_lookup
        self._max_seconds = max_seconds
        self._lock = Lock()
        self._active: ActiveFault | None = None
        self._timer: Timer | None = None
        self._surge: tuple[Thread, Event] | None = None
        self._faults: dict[str, Callable[[], None]] = {
            "kp-q1": self._pause_worker,
            "kp-q2": self._queue_malformed_message,
            "kp-q3": self._start_surge,
            "kp-a1": self._use_up_connections,
            "kp-a2": self._slow_the_address_lookup,
            "kp-a3": self._deploy_wrong_settings,
        }

    @property
    def fault_ids(self) -> list[str]:
        return list(self._faults)

    @property
    def active(self) -> ActiveFault | None:
        return self._active

    def start(self, fault_id: str) -> ActiveFault:
        begin = self._faults.get(fault_id)
        if begin is None:
            raise UnknownFaultError(f"There is no fault '{fault_id}'.")
        with self._lock:
            if self._active:
                raise FaultActiveError(f"{self._active.fault_id} is active. Reset it first.")
            begin()
            active = self._active = ActiveFault(fault_id, datetime.now(UTC))
            self._timer = Timer(self._max_seconds, self._expire, [active])
            self._timer.daemon = True
            self._timer.start()
        log.info("fault_started", fault_id=fault_id)
        return active

    def reset(self) -> None:
        """Return everything to normal. Safe to call at any time."""
        with self._lock:
            self._reset()

    def _expire(self, expired: ActiveFault) -> None:
        with self._lock:
            # Someone may have reset this fault and started another while we waited.
            if self._active is expired:
                log.warning("fault_expired", fault_id=expired.fault_id)
                self._reset()

    def _reset(self) -> None:
        if self._timer:
            self._timer.cancel()
            self._timer = None
        if self._surge:
            thread, stop = self._surge
            stop.set()
            thread.join(timeout=15)  # longer than its two HTTP timeouts
            self._surge = None
        # One command, so the worker cannot requeue a bad message between two deletions.
        # Unsent notifications are lost. That suits a laboratory but would not be a repair.
        self._redis.delete(PAUSED, QUEUE, IN_FLIGHT, SETTINGS)
        self._set_delay(NORMAL)
        # Asked and not remembered, because this service may have restarted during the fault.
        if not self._api_can_read_a_parcel():
            self._redis.set(RESTART, "1", ex=30)
        self._active = None
        log.info("reset_complete")

    def _api_can_read_a_parcel(self) -> bool:
        try:
            return self._client.get(f"/parcels/{uuid4()}").status_code == 404
        except httpx2.HTTPError:
            return False

    def _pause_worker(self) -> None:
        self._redis.set(PAUSED, "1")

    def _queue_malformed_message(self) -> None:
        # The worker expects an email address on every message.
        self._redis.lpush(QUEUE, new_message(str(uuid4()), recipient_phone="+61 2 5550 0199"))

    def _use_up_connections(self) -> None:
        # Each request keeps one database connection. The first that finds none left gets a 503.
        # The web server hangs up after an unexpected error, so no HTTP connection is used twice.
        path = f"/manifests/{quote(SUBURB_WITHOUT_PARCELS)}"
        for _ in range(20):
            answer = self._client.get(path, headers={"Connection": "close"})
            if answer.status_code == 503:
                return
        raise RuntimeError("The API still has a free connection.")

    def _slow_the_address_lookup(self) -> None:
        self._set_delay(SLOW_ANSWERS)

    def _set_delay(self, delay: Delay) -> None:
        self._address_lookup.put("/delay", json=delay.model_dump()).raise_for_status()

    def _deploy_wrong_settings(self) -> None:
        self._redis.set(SETTINGS, WRONG_SETTINGS.model_dump_json())

    def _start_surge(self) -> None:
        stop = Event()
        thread = Thread(
            target=send_traffic, args=(self._client, SURGE_BOOKINGS_PER_SECOND, stop), daemon=True
        )
        thread.start()
        self._surge = (thread, stop)


def create_app(injector: FaultInjector) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        # The active fault is only remembered in memory, so start from a known state.
        injector.reset()
        yield
        try:
            injector.reset()
        except httpx2.HTTPError as error:
            # When everything is stopped together, the other services may already be gone.
            log.warning("reset_incomplete", error=repr(error))

    app = FastAPI(title="Kookaburra fault injector (simulation only)", lifespan=lifespan)

    @app.get("/health")
    def health() -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
        return {"status": "ok"}

    @app.get("/faults")
    def list_faults() -> dict[str, object]:  # pyright: ignore[reportUnusedFunction]
        active = injector.active
        return {"faults": injector.fault_ids, "active": active._asdict() if active else None}

    @app.post("/faults/{fault_id}/start")
    def start_fault(fault_id: str) -> dict[str, object]:  # pyright: ignore[reportUnusedFunction]
        try:
            return injector.start(fault_id)._asdict()
        except UnknownFaultError as error:
            raise HTTPException(404, str(error)) from error
        except FaultActiveError as error:
            raise HTTPException(409, str(error)) from error

    @app.post("/reset")
    def reset() -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
        injector.reset()
        return {"status": "reset"}

    return app


def main() -> None:
    configure_logging("fault-injector")
    injector = FaultInjector(
        connect(os.environ["REDIS_URL"]),
        httpx2.Client(base_url=os.environ["PARCELS_API_URL"], timeout=5),
        httpx2.Client(base_url=os.environ["ADDRESS_LOOKUP_URL"], timeout=5),
    )
    uvicorn.run(create_app(injector), host="127.0.0.1", port=PORT, log_config=None)


if __name__ == "__main__":
    main()
