"""Puts together everything that is stored about one incident."""

from datetime import datetime
from uuid import UUID

from sqlalchemy.orm import Session

from sentinel.incidents.service import get_incident, list_events, lock_incident
from sentinel.investigations.service import list_investigations
from sentinel.remediation.service import list_requests
from sentinel.reports.render import render


def write_report(session: Session, incident_id: UUID, now: datetime) -> str:
    """Return the report as Markdown.

    It is written each time and never stored, so it cannot disagree with the records behind it.
    Those cannot be edited, so the same incident gives the same report.
    """
    get_incident(session, incident_id)
    # Otherwise the status and the timeline could come from before and after a change.
    incident = lock_incident(session, incident_id)
    return render(
        incident,
        list_events(session, incident_id),
        list_investigations(session, incident_id)[::-1],  # oldest first, as it happened
        list_requests(session, incident_id)[::-1],
        now,
    )
