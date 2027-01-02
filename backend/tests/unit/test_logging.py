"""A log is sent to other people when something breaks, so it must never hold a secret."""

from collections.abc import Iterator

import httpx2
import pytest
import structlog
from pydantic import SecretStr
from sqlalchemy.exc import OperationalError

from sentinel.core.config import Settings
from sentinel.core.db import build_engine
from sentinel.core.errors import RepairNotDoneError
from sentinel.core.logging import configure_logging
from sentinel.remediation.catalogue import Action
from sentinel.remediation.operations import OpsControl

SECRET = "q7Zr2LmX9vKd4TnB8wYc6HfJ3pGs5RaE"  # noqa: S105


@pytest.fixture(params=["json", "console"])
def log(request: pytest.FixtureRequest) -> Iterator[structlog.typing.FilteringBoundLogger]:
    configure_logging(Settings(database_url=SecretStr("unused"), log_format=request.param))
    yield structlog.get_logger()
    structlog.reset_defaults()


def test_a_failed_repair_does_not_log_the_token(
    log: structlog.typing.FilteringBoundLogger, capsys: pytest.CaptureFixture[str]
) -> None:
    def reply(_: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("no route")

    client = httpx2.Client(base_url="http://ops", transport=httpx2.MockTransport(reply))
    try:
        OpsControl(client, SecretStr(SECRET)).carry_out(Action.RESUME_WORKER)
    except RepairNotDoneError:
        log.warning("repair_not_done", exc_info=True)
    check(capsys.readouterr().out, "RepairNotDoneError")


def test_a_lost_database_does_not_log_the_password(
    log: structlog.typing.FilteringBoundLogger, capsys: pytest.CaptureFixture[str]
) -> None:
    engine = build_engine(f"postgresql+psycopg://sentinel:{SECRET}@127.0.0.1:1/sentinel")
    try:
        engine.connect()
    except OperationalError:
        log.exception("investigation_failed")
    check(capsys.readouterr().out, "OperationalError")


def check(written: str, error: str) -> None:
    assert error in written  # the reason is still there
    assert SECRET[:8] not in written
