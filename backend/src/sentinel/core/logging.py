"""Structured logging: one JSON object per line, or readable text for development."""

import logging

import structlog
from structlog.processors import ExceptionRenderer
from structlog.tracebacks import ExceptionDictTransformer

from sentinel.core.config import Settings

# The usual one also writes down the variables of every function that was running, and one of those
# can be a password or the token for repairs.
_EXCEPTIONS = ExceptionRenderer(ExceptionDictTransformer(show_locals=False))


def configure_logging(settings: Settings) -> None:
    processors: list[structlog.typing.Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
    ]
    if settings.log_format == "json":
        processors += [
            _EXCEPTIONS,
            structlog.processors.JSONRenderer(),
        ]
    else:
        processors.append(
            structlog.dev.ConsoleRenderer(exception_formatter=structlog.dev.plain_traceback)
        )

    level = logging.getLevelNamesMapping()[settings.log_level]
    structlog.configure(
        processors=processors,
        wrapper_class=structlog.make_filtering_bound_logger(level),
    )
