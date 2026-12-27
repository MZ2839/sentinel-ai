"""Carries out one investigation. For now that means collecting evidence; diagnosis comes next."""

from collections.abc import Callable
from datetime import datetime

import structlog
from sqlalchemy.orm import Session, sessionmaker

from sentinel.core.db import utc_now
from sentinel.core.errors import EvidenceSourceError
from sentinel.evidence.collect import collect_all
from sentinel.evidence.items import EvidenceItem, Window
from sentinel.evidence.runbooks import collect_runbooks
from sentinel.evidence.sources import EvidenceSource
from sentinel.investigations.models import EndReason
from sentinel.investigations.service import Job, claim_next, complete, fail

log = structlog.get_logger()


def run_next(
    sessions: sessionmaker[Session],
    source: EvidenceSource,
    clock: Callable[[], datetime] = utc_now,
) -> bool:
    """Carry out the next investigation in the queue. Return False if there is none."""
    with sessions() as session:
        job = claim_next(session, clock().replace(microsecond=0))
    if job is None:
        return False

    with structlog.contextvars.bound_contextvars(investigation_id=str(job.investigation_id)):
        log.info("investigation_started")
        try:
            items = _collect(sessions, source, job)
            with sessions() as session:
                saved = complete(session, job.investigation_id, items)
        except EvidenceSourceError as error:
            # Part of the evidence could look like all of it, so none is kept.
            log.warning("evidence_source_unavailable", detail=str(error), exc_info=True)
            _fail(sessions, job, EndReason.SOURCE_UNAVAILABLE, str(error))
        except Exception:
            # The details go to the log and not to people, who could not use them.
            log.exception("investigation_failed")
            _fail(sessions, job, EndReason.INTERNAL_ERROR, "Something went wrong. See the logs.")
        else:
            log.info("investigation_finished", evidence=len(items), saved=saved)
    return True


def _collect(
    sessions: sessionmaker[Session], source: EvidenceSource, job: Job
) -> list[EvidenceItem]:
    items = collect_all(source, Window.ending(job.started_at))
    # A new session, so that none was open while Prometheus and Loki were answering.
    with sessions() as session:
        return items + collect_runbooks(session, job.report, items, job.service_id)


def _fail(sessions: sessionmaker[Session], job: Job, reason: EndReason, detail: str) -> None:
    with sessions() as session:
        fail(session, job.investigation_id, reason, detail)
