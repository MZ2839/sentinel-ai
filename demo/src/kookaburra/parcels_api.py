"""The bookings API. A booking is saved, then a notification is queued for the worker.

It has one deliberate weakness. A list for a suburb without parcels fails, and the database
connection that it was using is never given back. After five of those, none is left.
"""

import os
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from datetime import datetime
from threading import Event, Thread
from time import perf_counter
from typing import Annotated, Protocol, cast
from urllib.parse import quote
from uuid import UUID, uuid4

import httpx2
import structlog
import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from prometheus_client import (
    Counter,
    Gauge,
    Histogram,
    make_asgi_app,  # pyright: ignore[reportUnknownVariableType]
)
from psycopg_pool import ConnectionPool, PoolTimeout
from pydantic import BaseModel, StringConstraints
from redis import Redis, RedisError
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from kookaburra.logs import configure_logging
from kookaburra.messages import QUEUE, connect, new_message
from kookaburra.settings import LiveSettings, watch_for_restart

MAX_CONNECTIONS = 5
CONNECTION_WAIT_SECONDS = 3

log = structlog.get_logger()

BOOKED = Counter("parcels_booked", "Parcels booked")
# Measured here and not by the worker, so that it can still be read when the worker is down.
QUEUE_DEPTH = Gauge("notification_queue_depth", "Notifications waiting to be sent")
REQUESTS = Counter("http_requests", "HTTP requests", ["method", "route", "status"])
DURATION = Histogram("http_request_duration_seconds", "HTTP request duration", ["method", "route"])
CONNECTIONS_IN_USE = Gauge("database_connections_in_use", "Database connections in use")
CONNECTIONS_LIMIT = Gauge("database_connections_limit", "Database connections that may be open")
ADDRESS_LOOKUP = Histogram(
    "address_lookup_seconds", "Time until the address service answered or we stopped waiting"
)


class Booking(BaseModel):
    recipient_email: Annotated[str, StringConstraints(pattern=r"^[^@\s]+@[^@\s]+$", max_length=200)]
    suburb: Annotated[str, StringConstraints(min_length=1, max_length=100)]


class Parcel(BaseModel):
    id: UUID
    suburb: str


class Manifest(BaseModel):
    """What a depot has to collect in one suburb."""

    suburb: str
    parcels: int
    oldest_booking: datetime


class ParcelStore(Protocol):
    def open(self) -> None: ...
    def close(self) -> None: ...
    def add(self, parcel_id: UUID, booking: Booking) -> None: ...
    def get(self, parcel_id: UUID) -> Parcel | None: ...
    def manifest(self, suburb: str) -> Manifest: ...
    def connections_in_use(self) -> int: ...


class PostgresParcelStore:
    def __init__(self, database_url: str) -> None:
        self._pool = ConnectionPool(
            database_url,
            min_size=1,
            max_size=MAX_CONNECTIONS,
            timeout=CONNECTION_WAIT_SECONDS,
            open=False,
            kwargs={"connect_timeout": 5},
        )

    def open(self) -> None:
        self._pool.open(wait=True, timeout=30)
        with self._pool.connection() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS parcels (
                    id uuid PRIMARY KEY,
                    recipient_email text NOT NULL,
                    suburb text NOT NULL,
                    booked_at timestamptz NOT NULL DEFAULT now()
                )
                """
            )

    def close(self) -> None:
        self._pool.close()

    def add(self, parcel_id: UUID, booking: Booking) -> None:
        with self._pool.connection() as connection:
            connection.execute(
                "INSERT INTO parcels (id, recipient_email, suburb) VALUES (%s, %s, %s)",
                (parcel_id, booking.recipient_email, booking.suburb),
            )

    def get(self, parcel_id: UUID) -> Parcel | None:
        with self._pool.connection() as connection:
            row = connection.execute(
                "SELECT id, suburb FROM parcels WHERE id = %s", (parcel_id,)
            ).fetchone()
        return Parcel(id=row[0], suburb=row[1]) if row else None

    def manifest(self, suburb: str) -> Manifest:
        connection = self._pool.getconn()
        rows = connection.execute(
            "SELECT booked_at FROM parcels WHERE suburb = %s ORDER BY booked_at DESC LIMIT 500",
            (suburb,),
        ).fetchall()
        # The deliberate weakness. min() fails when there are no rows, and the next line, which
        # gives the connection back, is then skipped. The other methods use "with" instead.
        manifest = Manifest(suburb=suburb, parcels=len(rows), oldest_booking=min(rows)[0])
        connection.commit()
        self._pool.putconn(connection)
        return manifest

    def connections_in_use(self) -> int:
        stats = self._pool.get_stats()
        return stats.get("pool_size", 0) - stats.get("pool_available", 0)


class AddressBook:
    """Asks another company whether a suburb exists. We wait only as long as the settings say."""

    def __init__(self, client: httpx2.Client, timeout_seconds: Callable[[], float]) -> None:
        self._client = client
        self._timeout_seconds = timeout_seconds

    def check(self, suburb: str) -> None:
        timeout = self._timeout_seconds()
        try:
            with ADDRESS_LOOKUP.time():
                self._client.get(
                    f"/suburbs/{quote(suburb, safe='')}", timeout=timeout
                ).raise_for_status()
        except httpx2.TimeoutException as error:
            log.error("address_lookup_timeout", waited_seconds=timeout)
            raise HTTPException(503, "The address could not be checked") from error
        except httpx2.HTTPError as error:
            log.error("address_lookup_failed", error=repr(error))
            raise HTTPException(503, "The address could not be checked") from error


class TelemetryMiddleware:
    """Counts, times and logs every request except health checks and metric scrapes."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"].startswith(("/health", "/metrics")):
            await self.app(scope, receive, send)
            return

        status = 500
        started = perf_counter()

        async def record_status(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, record_status)
        finally:
            seconds = perf_counter() - started
            # The route pattern, not the path. Every parcel ID would create a new time series.
            route = getattr(scope.get("route"), "path", "unmatched")
            REQUESTS.labels(scope["method"], route, status).inc()
            DURATION.labels(scope["method"], route).observe(seconds)
            log.info(
                "request_finished",
                method=scope["method"],
                route=route,
                status=status,
                duration_ms=round(seconds * 1000, 1),
            )


def create_app(store: ParcelStore, redis: Redis, addresses: AddressBook) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        store.open()
        log.info("api_started")
        yield
        store.close()

    def queue_depth() -> float:
        try:
            return float(redis.llen(QUEUE))
        except RedisError:
            return float("nan")  # unknown, which is different from empty

    QUEUE_DEPTH.set_function(queue_depth)
    CONNECTIONS_IN_USE.set_function(store.connections_in_use)
    CONNECTIONS_LIMIT.set(MAX_CONNECTIONS)

    app = FastAPI(title="Kookaburra Parcels (simulated)", lifespan=lifespan)
    app.add_middleware(TelemetryMiddleware)
    app.mount("/metrics", cast(ASGIApp, make_asgi_app()))

    @app.exception_handler(PoolTimeout)
    def no_free_connection(_: Request, __: Exception) -> JSONResponse:  # pyright: ignore[reportUnusedFunction]
        log.error("database_connection_timeout", waited_seconds=CONNECTION_WAIT_SECONDS)
        return JSONResponse({"detail": "The booking system is busy"}, 503)

    @app.get("/health")
    def health() -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
        return {"status": "ok"}

    @app.post("/parcels", status_code=201)
    def book_parcel(booking: Booking) -> Parcel:  # pyright: ignore[reportUnusedFunction]
        addresses.check(booking.suburb)
        parcel_id = uuid4()
        store.add(parcel_id, booking)
        # A crash between these two lines loses the notification. A real system would write
        # both to the database together, which is called the outbox pattern.
        redis.lpush(QUEUE, new_message(str(parcel_id), recipient_email=booking.recipient_email))
        BOOKED.inc()
        return Parcel(id=parcel_id, suburb=booking.suburb)

    @app.get("/parcels/{parcel_id}")
    def track_parcel(parcel_id: UUID) -> Parcel:  # pyright: ignore[reportUnusedFunction]
        parcel = store.get(parcel_id)
        if parcel is None:
            raise HTTPException(404, "No such parcel")
        return parcel

    @app.get("/manifests/{suburb}")
    def read_manifest(suburb: str) -> Manifest:  # pyright: ignore[reportUnusedFunction]
        return store.manifest(suburb)

    return app


def main() -> None:
    configure_logging("parcels-api")
    redis = connect(os.environ["REDIS_URL"])
    settings = LiveSettings(redis)
    app = create_app(
        PostgresParcelStore(os.environ["DATABASE_URL"]),
        redis,
        AddressBook(
            httpx2.Client(base_url=os.environ["ADDRESS_LOOKUP_URL"]),
            lambda: settings.current().address_lookup_timeout_seconds,
        ),
    )
    Thread(target=watch_for_restart, args=(redis, Event()), daemon=True).start()
    # log_config=None sends uvicorn's own lines, including tracebacks, through our logging.
    uvicorn.run(app, host="0.0.0.0", port=8000, log_config=None, access_log=False)  # noqa: S104


if __name__ == "__main__":
    main()
