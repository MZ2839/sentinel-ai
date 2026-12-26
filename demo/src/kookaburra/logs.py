"""JSON logs, written to stdout and, for services the investigator may see, to a file.

Alloy reads the files and sends them to Loki. The usual alternative reads container output
through the Docker socket, which would give a log collector control of the whole host.
"""

import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

import structlog


def configure_logging(service: str) -> None:
    shared: list[structlog.typing.Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.format_exc_info,
    ]
    structlog.configure(
        processors=[*shared, structlog.stdlib.ProcessorFormatter.wrap_for_formatter],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
    )

    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stdout)]
    # Only set for services whose logs belong in Loki.
    if directory := os.environ.get("LOG_DIR"):
        path = Path(directory) / f"{service}.log"
        handlers.append(RotatingFileHandler(path, maxBytes=10_000_000, backupCount=1))

    # Libraries such as uvicorn use standard logging. This gives their lines the same format.
    formatter = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=shared,
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            structlog.processors.JSONRenderer(),
        ],
    )
    for handler in handlers:
        handler.setFormatter(formatter)
    logging.basicConfig(level=logging.INFO, handlers=handlers, force=True)
    logging.getLogger("httpx2").setLevel(logging.WARNING)  # one line per request otherwise
