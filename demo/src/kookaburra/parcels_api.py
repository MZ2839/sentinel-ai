"""The bookings API. A booking is saved, then a notification is queued for the worker."""

import os
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from time import perf_counter
from typing import Annotated, Protocol, cast
from uuid import UUID, uuid4

import structlog
import uvicorn
from fastapi import FastAPI, HTTPException
from prometheus_client import (
    Counter,
    Gauge,
    Histogram,
    make_asgi_app,  # pyright: ignore[reportUnknownVariableType]
)
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, StringConstraints
from redis import Redis, RedisError
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from kookaburra.logs import configure_logging
from kookaburra.messages import QUEUE, connect, new_message

log = structlog.get_logger()

BOOKED = Counter("parcels_booked", "Parcels booked")
# Measured here and not by the worker, so that it can still be read when the worker is down.
QUEUE_DEPTH = Gauge("notification_queue_depth", "Notifications waiting to be sent")
REQUESTS = Counter("http_requests", "HTTP requests", ["method", "route", "status"])
DURATION = Histogram("http_request_duration_seconds", "HTTP request duration", ["method", "route"])


class Booking(BaseModel):
    recipient_email: Annotated[str, StringConstraints(pattern=r"^[^@\s]+@[^@\s]+$", max_length=200)]
    suburb: Annotated[str, StringConstraints(min_length=1, max_length=100)]


class Parcel(BaseModel):
    id: UUID
    suburb: str


class ParcelStore(Protocol):
    def open(self) -> None: ...
    def close(self) -> None: ...
    def add(self, parcel_id: UUID, booking: Booking) -> None: ...
    def get(self, parcel_id: UUID) -> Parcel | None: ...


class PostgresParcelStore:
    def __init__(self, database_url: str) -> None:
        self._pool = ConnectionPool(
            database_url, min_size=1, max_size=5, open=False, kwargs={"connect_timeout": 5}
        )

    def open(self) -> None:
        self._pool.open(wait=True)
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


def create_app(store: ParcelStore, redis: Redis) -> FastAPI:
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

    app = FastAPI(title="Kookaburra Parcels (simulated)", lifespan=lifespan)
    app.add_middleware(TelemetryMiddleware)
    app.mount("/metrics", cast(ASGIApp, make_asgi_app()))

    @app.get("/health")
    def health() -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
        return {"status": "ok"}

    @app.post("/parcels", status_code=201)
    def book_parcel(booking: Booking) -> Parcel:  # pyright: ignore[reportUnusedFunction]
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

    return app


def main() -> None:
    configure_logging("parcels-api")
    app = create_app(
        PostgresParcelStore(os.environ["DATABASE_URL"]),
        connect(os.environ["REDIS_URL"]),
    )
    # log_config=None sends uvicorn's own lines, including tracebacks, through our logging.
    uvicorn.run(app, host="0.0.0.0", port=8000, log_config=None, access_log=False)  # noqa: S104


if __name__ == "__main__":
    main()
