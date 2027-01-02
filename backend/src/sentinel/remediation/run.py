"""Carries out approved repairs and measures them. The worker calls both functions repeatedly."""

from collections.abc import Callable
from datetime import datetime

import structlog
from sqlalchemy.orm import Session, sessionmaker

from sentinel.core.db import utc_now
from sentinel.core.errors import EvidenceSourceError, RepairNotDoneError, RepairUnknownError
from sentinel.evidence.sources import EvidenceSource
from sentinel.remediation.checks import TIME_LIMIT, first_check, measure, nothing_measured
from sentinel.remediation.models import ExecutionStatus
from sentinel.remediation.operations import Operations
from sentinel.remediation.service import (
    Repair,
    Repaired,
    claim_next,
    list_unmeasured,
    record_done,
    record_failure,
    record_measurements,
)

log = structlog.get_logger()


def repair_next(
    sessions: sessionmaker[Session],
    operations: Operations,
    clock: Callable[[], datetime] = utc_now,
) -> bool:
    """Carry out the next approved repair, once. Return False if there is none."""
    with sessions() as session:
        repair = claim_next(session, clock())
    if repair is None:
        return False

    with structlog.contextvars.bound_contextvars(execution_id=str(repair.execution_id)):
        log.info("repair_started", action=repair.action)
        try:
            changed = operations.carry_out(repair.action)
        except RepairNotDoneError as error:
            log.warning("repair_not_done", detail=str(error), exc_info=True)
            detail = f"{error} Nothing was changed."
            _fail(sessions, repair, ExecutionStatus.FAILED, detail)
        except Exception as error:
            # Anything unexpected may have happened after the request was sent.
            log.warning("repair_unknown", exc_info=True)
            reason = (
                str(error) if isinstance(error, RepairUnknownError) else "Something went wrong."
            )
            detail = f"{reason} The repair may or may not have been carried out. Check by hand."
            _fail(sessions, repair, ExecutionStatus.UNKNOWN, detail)
        else:
            with sessions() as session:
                saved = record_done(session, repair, changed)
            log.info("repair_done", changed=changed, saved=saved)
    return True


def measure_repairs(
    sessions: sessionmaker[Session],
    source: EvidenceSource,
    clock: Callable[[], datetime] = utc_now,
) -> bool:
    """Look once at each repair that is waiting to be judged. Return whether any was finished.

    Nothing waits here, so that investigations can continue in the meantime.
    """
    with sessions() as session:
        waiting = list_unmeasured(session)
    finished = [_measure(sessions, source, repaired, clock()) for repaired in waiting]
    return any(finished)


def _measure(
    sessions: sessionmaker[Session], source: EvidenceSource, repaired: Repaired, now: datetime
) -> bool:
    if now < repaired.repaired_at + first_check(repaired.action):
        return False
    try:
        results = measure(source, repaired.action, repaired.repaired_at, now)
    except EvidenceSourceError as error:
        log.warning("repair_not_measured", detail=str(error))
        results = nothing_measured(repaired.action)
    worked = all(result.passed for result in results)
    if not worked and now < repaired.repaired_at + TIME_LIMIT:
        return False  # it may only need more time
    with sessions() as session:
        saved = record_measurements(session, repaired, results)
    log.info("repair_measured", execution_id=str(repaired.execution_id), worked=worked, saved=saved)
    return True


def _fail(
    sessions: sessionmaker[Session], repair: Repair, status: ExecutionStatus, detail: str
) -> None:
    with sessions() as session:
        record_failure(session, repair, status, detail)
