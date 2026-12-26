"""Builds the web application."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from sentinel.api.middleware import RequestLogMiddleware
from sentinel.api.routes import health, incidents
from sentinel.core.config import Settings
from sentinel.core.db import build_engine, build_session_factory
from sentinel.core.errors import NotFoundError, SentinelError
from sentinel.core.logging import configure_logging


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create the app. Tests pass their own settings; otherwise they come from the environment."""
    settings = settings or Settings()  # pyright: ignore[reportCallIssue]
    configure_logging(settings)
    engine = build_engine(settings.database_url.get_secret_value())

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        yield
        engine.dispose()

    app = FastAPI(title="Sentinel AI", version="0.1.0", lifespan=lifespan)
    app.state.session_factory = build_session_factory(engine)
    app.add_middleware(RequestLogMiddleware)
    app.add_exception_handler(SentinelError, _handle_domain_error)
    app.include_router(health)
    app.include_router(incidents)
    return app


async def _handle_domain_error(_: Request, error: Exception) -> JSONResponse:
    # Everything except "not found" is a conflict with the incident's current state.
    code = error.code if isinstance(error, SentinelError) else SentinelError.code
    http_status = (
        status.HTTP_404_NOT_FOUND if isinstance(error, NotFoundError) else status.HTTP_409_CONFLICT
    )
    return JSONResponse({"error": {"code": code, "message": str(error)}}, http_status)
