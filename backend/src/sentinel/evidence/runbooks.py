"""Turns runbook sections into evidence."""

from collections.abc import Iterable
from uuid import UUID

from sqlalchemy.orm import Session

from sentinel.evidence.items import EvidenceItem, EvidenceKind
from sentinel.knowledge.search import search_runbooks


def search_words(report: str, evidence: Iterable[EvidenceItem]) -> str:
    """Search with the report and with whatever the metrics and logs show to be unusual.

    The report alone is not enough. Customers write about emails that did not arrive, and runbooks
    are about queues, messages and workers.
    """
    return "\n".join([report, *(item.headline for item in evidence if item.unusual)])


def collect_runbooks(
    session: Session, report: str, evidence: Iterable[EvidenceItem], service_id: UUID | None = None
) -> list[EvidenceItem]:
    return [
        EvidenceItem(
            EvidenceKind.RUNBOOK,
            f"Runbook: {section.slug}, version {section.version}",
            f"{section.heading}\n{section.content}",
            chunk_id=section.chunk_id,
        )
        for section in search_runbooks(session, search_words(report, evidence), service_id)
    ]
