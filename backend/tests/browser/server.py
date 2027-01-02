"""The real API, database and worker steps, for the browser tests in frontend/e2e.

Only the model, the evidence and the repair service are stand-ins: one answer that never changes, a
recording, and a repair that always works. Started by frontend/e2e/compose.yaml. It fills the
database with accounts whose password is written here, so the name of the database must end in
"_test".
"""

import json
from collections.abc import Mapping
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from threading import Event, Thread
from typing import Any

import uvicorn
from alembic import command
from alembic.config import Config
from pydantic import SecretStr
from sqlalchemy import make_url

from sentinel.api.app import create_app
from sentinel.auth.permissions import Role
from sentinel.auth.schemas import UserCreate
from sentinel.auth.service import create_user
from sentinel.core.config import Settings
from sentinel.core.db import build_engine, build_session_factory, utc_now
from sentinel.evidence.catalogue import Metric, Service
from sentinel.evidence.collect import collect_all
from sentinel.evidence.items import Window, label
from sentinel.evidence.recording import RecordedSource, Recording
from sentinel.evidence.sources import EventCount, LogLine, Period, Point
from sentinel.investigations.run import run_next
from sentinel.knowledge.documents import read_folder
from sentinel.knowledge.service import load_runbooks
from sentinel.llm.provider import ModelReply
from sentinel.remediation.catalogue import Action
from sentinel.remediation.checks import STEP, first_check
from sentinel.remediation.run import measure_repairs, repair_next
from sentinel.worker import run_until

PASSWORD = "only for browser tests"  # noqa: S105
RECORDING = Recording.model_validate_json(
    (Path(__file__).parents[1] / "recordings" / "kp-q1.json").read_text()
)


class PreparedModel:
    """Says every time that the worker is paused, and cites the evidence that shows it."""

    model = "prepared answer"
    external = False
    max_output_tokens = 1_500

    def __init__(self) -> None:
        items = collect_all(RecordedSource(RECORDING), Window.ending(RECORDING.ended_at))
        queue, paused = (
            next(label(n) for n, item in enumerate(items, start=1) if words in item.content)
            for words in ("Notifications waiting in the queue", '"consumption_paused"')
        )
        cause = {
            "explanation": f"The queue grows ({queue}) and the worker is paused ({paused}).",
            "cause": "worker_paused",
            "supports": [queue, paused],
            "contradicts": [],
        }
        self._answer = json.dumps({"causes": [cause]})

    def cost_usd(self, input_tokens: int, output_tokens: int) -> Decimal:
        return Decimal(0)

    def ask(
        self, system: str, prompt: str, schema: Mapping[str, Any], seconds: float
    ) -> ModelReply:
        return ModelReply(self._answer, True, 100, 10)


class Replay:
    """The recording, moved in time so that it ends when the investigation starts.

    Without this, an investigation would start on the day of the recording and end today.
    """

    def __init__(self, ending: datetime) -> None:
        self._source = RecordedSource(RECORDING)
        self._moved = ending - RECORDING.ended_at

    def metric(self, metric: Metric, period: Period) -> list[Point]:
        points = self._source.metric(metric, self._recorded(period))
        return [Point(point.at + self._moved, point.value) for point in points]

    def event_counts(self, service: Service, period: Period) -> list[EventCount]:
        return self._source.event_counts(service, self._recorded(period))

    def newest_lines(
        self, service: Service, level: str, event: str, period: Period, limit: int
    ) -> list[LogLine]:
        lines = self._source.newest_lines(service, level, event, self._recorded(period), limit)
        return [LogLine(line.at + self._moved, line.fields) for line in lines]

    def _recorded(self, period: Period) -> Period:
        return Period(period.start - self._moved, period.end - self._moved)


class WorkingRepair:
    def carry_out(self, action: Action) -> bool:
        return True


class RecoveredCompany:
    """What is measured after the repair: a short queue, and emails that are being sent."""

    def metric(self, metric: Metric, period: Period) -> list[Point]:
        value = {Metric.QUEUE_LENGTH: 2.0, Metric.EMAIL_RATE: 2.1}[metric]
        count = int((period.end - period.start) / STEP) + 1
        return [Point(period.start + STEP * n, value) for n in range(count)]

    def event_counts(self, service: Service, period: Period) -> list[EventCount]:
        return []

    def newest_lines(
        self, service: Service, level: str, event: str, period: Period, limit: int
    ) -> list[LogLine]:
        return []


def main() -> None:
    settings = Settings()  # pyright: ignore[reportCallIssue]
    url = settings.database_url.get_secret_value()
    if not (make_url(url).database or "").endswith("_test"):
        raise SystemExit("The name of the database must end in _test.")
    command.upgrade(Config("alembic.ini"), "head")
    sessions = build_session_factory(build_engine(url))
    with sessions() as session:
        load_runbooks(session, read_folder(Path("/knowledge")))
        for role in Role:
            email, name = f"{role}@example.com", role.capitalize()
            create_user(
                session,
                UserCreate(email=email, name=name, role=role, password=SecretStr(PASSWORD)),
            )

    model = PreparedModel()

    def work() -> bool:
        now = utc_now().replace(microsecond=0)  # a recording is found by whole seconds
        # The second clock is ahead, so that nobody has to wait for the time a repair needs.
        return (
            repair_next(sessions, WorkingRepair())
            or measure_repairs(
                sessions,
                RecoveredCompany(),
                lambda: utc_now() + first_check(Action.RESUME_WORKER) + timedelta(seconds=1),
            )
            or run_next(sessions, Replay(now), model, lambda: now)
        )

    Thread(target=run_until, args=(Event(), work, 0.5), daemon=True).start()
    uvicorn.run(create_app(settings), host="0.0.0.0", port=8000, access_log=False)  # noqa: S104


if __name__ == "__main__":
    main()
