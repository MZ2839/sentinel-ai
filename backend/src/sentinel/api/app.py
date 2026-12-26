"""Builds the web application."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request, status
from fastapi.responses import JSONResponse

from sentinel.api.auth import auth
from sentinel.api.dependencies import reject_cross_site
from sentinel.api.middleware import RequestLogMiddleware
from sentinel.api.routes import health, incidents
from sentinel.core.config import Settings
from sentinel.core.db import build_engine, build_session_factory
from sentinel.core.errors import (
    NotFoundError,
    NotSignedInError,
    PermissionDeniedError,
    SentinelError,
    TooManyAttemptsError,
)
from sentinel.core.logging import configure_logging

# Any other domain error is a conflict with the current state of the data.
_STATUS_CODES: dict[type[SentinelError], int] = {
    NotSignedInError: status.HTTP_401_UNAUTHORIZED,
    PermissionDeniedError: status.HTTP_403_FORBIDDEN,
    NotFoundError: status.HTTP_404_NOT_FOUND,
    TooManyAttemptsError: status.HTTP_429_TOO_MANY_REQUESTS,
}


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create the app. Tests pass their own settings; otherwise they come from the environment."""
    settings = settings or Settings()  # pyright: ignore[reportCallIssue]
    configure_logging(settings)
    engine = build_engine(settings.database_url.get_secret_value())

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        yield
        engine.dispose()

    app = FastAPI(
        title="Sentinel AI",
        version="0.1.0",
        lifespan=lifespan,
        dependencies=[Depends(reject_cross_site)],
    )
    app.state.cookie_secure = settings.cookie_secure
    app.state.session_factory = build_session_factory(engine)
    app.add_middleware(RequestLogMiddleware)
    app.add_exception_handler(SentinelError, _handle_domain_error)
    app.include_router(health)
    app.include_router(auth)
    app.include_router(incidents)
    return app


async def _handle_domain_error(_: Request, error: Exception) -> JSONResponse:
    code = error.code if isinstance(error, SentinelError) else SentinelError.code
    http_status = next(
        (value for kind, value in _STATUS_CODES.items() if isinstance(error, kind)),
        status.HTTP_409_CONFLICT,
    )
    return JSONResponse({"error": {"code": code, "message": str(error)}}, http_status)
