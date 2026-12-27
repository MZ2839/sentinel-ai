"""Loads runbooks into the database."""

from collections.abc import Iterable, Sequence
from typing import NamedTuple
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from sentinel.core.errors import InvalidRunbookError
from sentinel.incidents.models import MonitoredService
from sentinel.knowledge.documents import Runbook
from sentinel.knowledge.models import DocumentChunk, DocumentStatus, KnowledgeDocument


class LoadResult(NamedTuple):
    added: list[str]
    unchanged: list[str]
    retired: list[str]
    restored: list[str]


def load_runbooks(session: Session, runbooks: Sequence[Runbook]) -> LoadResult:
    """Make the database match these runbooks. Either all of them are saved or none are."""
    result = LoadResult([], [], [], [])
    stored: dict[str, dict[int, KnowledgeDocument]] = {}
    for document in session.scalars(select(KnowledgeDocument)):
        stored.setdefault(document.slug, {})[document.version] = document
    services = {service.slug: service.id for service in session.scalars(select(MonitoredService))}

    try:
        for runbook in runbooks:
            versions = stored.pop(runbook.slug, {})
            _save(session, runbook, versions, _find_service(services, runbook), result)
        # What is left has no file any more. Without this, a deleted runbook would still be found.
        for slug, versions in stored.items():
            if _retire(versions.values()):
                result.retired.append(slug)
        session.commit()
    except Exception:
        session.rollback()
        raise
    return result


def _save(
    session: Session,
    runbook: Runbook,
    versions: dict[int, KnowledgeDocument],
    service_id: UUID | None,
    result: LoadResult,
) -> None:
    slug, details = runbook.slug, runbook.details
    newest = max(versions, default=0)
    if details.version < newest:
        raise InvalidRunbookError(f"{slug}: version {newest} is already loaded, which is newer.")

    document = versions.get(details.version)
    if document is None:
        _retire(versions.values())
        session.flush()  # the database allows one current version, so the old one goes first
        document = KnowledgeDocument(
            slug=slug,
            version=details.version,
            title=details.title,
            content_hash=runbook.content_hash,
            chunks=[
                DocumentChunk(position=position, heading=section.heading, content=section.content)
                for position, section in enumerate(runbook.sections)
            ],
        )
        session.add(document)
        result.added.append(slug)
    elif document.content_hash != runbook.content_hash:
        # Evidence may already quote this version, so its text must stay what it was.
        raise InvalidRunbookError(
            f"{slug}: the text has changed, so the version must go up from {details.version}."
        )
    elif document.status is details.status:
        result.unchanged.append(slug)
    elif details.status is DocumentStatus.RETIRED:
        result.retired.append(slug)
    else:
        result.restored.append(slug)
    document.status = details.status
    document.service_id = service_id


def _retire(documents: Iterable[KnowledgeDocument]) -> bool:
    """Return whether any of them was current."""
    current = [d for d in documents if d.status is DocumentStatus.CURRENT]
    for document in current:
        document.status = DocumentStatus.RETIRED
    return bool(current)


def _find_service(services: dict[str, UUID], runbook: Runbook) -> UUID | None:
    slug = runbook.details.service
    if slug is None:
        return None
    if slug not in services:
        raise InvalidRunbookError(f"{runbook.slug}: there is no service called '{slug}'.")
    return services[slug]
