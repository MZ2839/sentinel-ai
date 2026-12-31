"""Carries out one investigation: collect evidence, save it, ask the model, check its answer."""

import time
from collections.abc import Callable
from datetime import datetime

import structlog
from sqlalchemy.orm import Session, sessionmaker

from sentinel.core.db import utc_now
from sentinel.core.errors import EvidenceSourceError, LimitReachedError, ModelUnavailableError
from sentinel.evidence.collect import collect_all
from sentinel.evidence.items import EvidenceItem, Window
from sentinel.evidence.runbooks import collect_runbooks
from sentinel.evidence.sources import EvidenceSource
from sentinel.investigations.diagnosis import Attempt, diagnose, judge
from sentinel.investigations.limits import DEFAULT_LIMITS, Limits
from sentinel.investigations.models import EndReason
from sentinel.investigations.service import (
    WORKING_TIME,
    Job,
    claim_next,
    complete,
    fail,
    record_attempt,
    save_evidence,
)
from sentinel.llm.provider import ModelProvider

log = structlog.get_logger()


def run_next(
    sessions: sessionmaker[Session],
    source: EvidenceSource,
    model: ModelProvider,
    clock: Callable[[], datetime] = utc_now,
    limits: Limits = DEFAULT_LIMITS,
) -> bool:
    """Carry out the next investigation in the queue. Return False if there is none."""
    with sessions() as session:
        job = claim_next(session, clock().replace(microsecond=0))
    if job is None:
        return False

    deadline = time.monotonic() + WORKING_TIME.total_seconds()
    with structlog.contextvars.bound_contextvars(investigation_id=str(job.investigation_id)):
        log.info("investigation_started")
        try:
            items = _collect(sessions, source, job)
            with sessions() as session:
                in_time = save_evidence(session, job, items)
            if in_time:
                in_time = _diagnose(sessions, model, job, items, deadline, limits)
        except EvidenceSourceError as error:
            # Part of the evidence could look like all of it, so none is kept.
            log.warning("evidence_source_unavailable", detail=str(error), exc_info=True)
            _fail(sessions, job, EndReason.SOURCE_UNAVAILABLE, str(error))
        except ModelUnavailableError as error:
            log.warning("model_unavailable", detail=str(error), exc_info=True)
            _fail(sessions, job, EndReason.MODEL_UNAVAILABLE, f"{error} The evidence was kept.")
        except LimitReachedError as error:
            log.warning("limit_reached", detail=str(error))
            _fail(sessions, job, EndReason.LIMIT_REACHED, f"{error} The evidence was kept.")
        except Exception:
            # The details go to the log and not to people, who could not use them.
            log.exception("investigation_failed")
            _fail(sessions, job, EndReason.INTERNAL_ERROR, "Something went wrong. See the logs.")
        else:
            log.info("investigation_finished", evidence=len(items), saved=in_time)
    return True


def _collect(
    sessions: sessionmaker[Session], source: EvidenceSource, job: Job
) -> list[EvidenceItem]:
    items = collect_all(source, Window.ending(job.started_at))
    # A new session, so that none was open while Prometheus and Loki were answering.
    with sessions() as session:
        return items + collect_runbooks(session, job.report, items, job.service_id)


def _diagnose(
    sessions: sessionmaker[Session],
    model: ModelProvider,
    job: Job,
    items: list[EvidenceItem],
    deadline: float,
    limits: Limits,
) -> bool:
    """No session is open while the model is thinking, which can take a minute."""

    def record(attempt: Attempt) -> None:
        log.info("model_answered", **attempt._asdict())
        with sessions() as session:
            record_attempt(session, job, attempt)

    answer = diagnose(model, job.report, items, lambda: deadline - time.monotonic(), record, limits)
    with sessions() as session:
        if answer is None:
            detail = "The AI model gave no answer that passed the checks. The evidence was kept."
            return fail(session, job, EndReason.ANSWER_REFUSED, detail)
        return complete(session, job, answer, judge(answer, items))


def _fail(sessions: sessionmaker[Session], job: Job, reason: EndReason, detail: str) -> None:
    with sessions() as session:
        fail(session, job, reason, detail)
