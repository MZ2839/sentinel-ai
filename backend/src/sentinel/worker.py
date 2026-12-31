"""The worker: a separate process that carries out investigations and approved repairs.

It is the only part of Sentinel on the simulated company's networks. The API, which people can
reach, is not.
"""

import signal
from collections.abc import Callable
from threading import Event
from types import FrameType

import httpx2
import structlog
from sqlalchemy.exc import SQLAlchemyError

from sentinel.core.config import ModelSettings, OperationsSettings, Settings, TelemetrySettings
from sentinel.core.db import build_engine, build_session_factory, utc_now
from sentinel.core.logging import configure_logging
from sentinel.evidence.sources import LiveSource
from sentinel.investigations.limits import Limits
from sentinel.investigations.run import run_next
from sentinel.investigations.service import fail_interrupted
from sentinel.llm.choose import open_model
from sentinel.remediation.operations import OpsControl
from sentinel.remediation.run import measure_repairs, repair_next
from sentinel.remediation.service import close_unanswered, give_up_on_interrupted

POLL_SECONDS = 2.0

log = structlog.get_logger()


def main() -> None:
    settings = Settings()  # pyright: ignore[reportCallIssue]
    telemetry = TelemetrySettings()
    llm = ModelSettings()
    limits = Limits(tokens=llm.llm_max_tokens, cost_usd=llm.llm_max_cost_usd)
    ops = OperationsSettings()  # pyright: ignore[reportCallIssue]
    configure_logging(settings)
    engine = build_engine(settings.database_url.get_secret_value())
    sessions = build_session_factory(engine)

    # Docker sends SIGTERM before it stops a container. The current investigation is finished.
    stop = Event()

    def finish_and_stop(_number: int, _frame: FrameType | None) -> None:
        stop.set()

    signal.signal(signal.SIGTERM, finish_and_stop)
    signal.signal(signal.SIGINT, finish_and_stop)

    with (
        httpx2.Client(base_url=telemetry.prometheus_url, timeout=5) as prometheus,
        httpx2.Client(base_url=telemetry.loki_url, timeout=5) as loki,
        httpx2.Client(base_url=ops.ops_url) as ops_control,
        open_model(llm) as model,
    ):
        source = LiveSource(prometheus, loki)
        operations = OpsControl(ops_control, ops.ops_token)

        def work() -> bool:
            with sessions() as session:
                if count := fail_interrupted(session, utc_now()):
                    log.warning("investigations_interrupted", count=count)
                if count := give_up_on_interrupted(session, utc_now()):
                    log.warning("repairs_interrupted", count=count)
                if count := close_unanswered(session, utc_now()):
                    log.info("requests_closed", count=count)
            # Repairs first, because an approval expires and an investigation can wait.
            return (
                repair_next(sessions, operations)
                or measure_repairs(sessions, source)
                or run_next(sessions, source, model, limits=limits)
            )

        log.info("worker_started", model=model.model, external=model.external)
        run_until(stop, work)
    engine.dispose()
    log.info("worker_stopped")


def run_until(stop: Event, work: Callable[[], bool], wait_seconds: float = POLL_SECONDS) -> None:
    """Call `work` until told to stop, waiting only when there was nothing to do."""
    while not stop.is_set():
        try:
            busy = work()
        except SQLAlchemyError as error:
            # The database may be restarting. The type only, because the message can hold details.
            log.warning("database_unavailable", error_type=type(error).__name__)
            busy = False
        if not busy:
            stop.wait(wait_seconds)


if __name__ == "__main__":
    main()
