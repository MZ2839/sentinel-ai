"""Runs the recorded cases and writes the results. Start it with `evals/run.sh`.

Each case goes through the same code as a real investigation: the same evidence, the same runbook
search, the same question, the same checks. Only the source of the metrics and logs is different.
"""

import argparse
import sys
import time
from collections.abc import Callable, Generator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from os import environ
from pathlib import Path
from random import Random
from typing import NamedTuple

import httpx2
from pydantic import BaseModel
from sqlalchemy.orm import Session

from evals.cases import FOLDER, ROOT, Case, Label, Split, load_cases, load_labels
from evals.report import describe
from evals.rules import diagnose_by_rules
from evals.scoring import Configuration, Run, is_right
from sentinel.core.config import ModelSettings, Settings
from sentinel.core.db import build_engine
from sentinel.core.errors import LimitReachedError, ModelUnavailableError
from sentinel.evidence.collect import collect_all
from sentinel.evidence.items import EvidenceItem, Window
from sentinel.evidence.recording import RecordedSource
from sentinel.evidence.runbooks import collect_runbooks
from sentinel.investigations.causes import Cause
from sentinel.investigations.diagnosis import PROMPT_VERSION, Attempt, Outcome, diagnose, judge
from sentinel.investigations.service import WORKING_TIME
from sentinel.knowledge.documents import read_folder
from sentinel.knowledge.service import load_runbooks
from sentinel.llm.choose import open_model
from sentinel.llm.provider import ModelProvider

RESULTS = FOLDER / "results"


class About(BaseModel):
    """What produced the results. The commit covers the code, prompt, runbooks and cases."""

    note: str = "Measured on a simulated company. None of this data is real."
    split: Split
    repeats: int
    started_at: datetime
    commit: str  # ends in "-dirty" if a file had changed since
    prompt_version: int = PROMPT_VERSION
    model: str | None = None
    model_digest: str | None = None
    context_tokens: int | None = None
    ollama: str | None = None


class Results(BaseModel):
    about: About
    runs: list[Run]


class Material(NamedTuple):
    """Everything that is known about a case before a model is asked."""

    case: Case
    items: list[EvidenceItem]
    runbooks: list[EvidenceItem]
    by_rules: Cause
    misses: int


@contextmanager
def temporary_runbooks(database_url: str) -> Generator[Session]:
    """Load this folder's runbooks for searching, and undo it afterwards.

    Searching has to use PostgreSQL, because that is what is being measured.
    """
    engine = build_engine(database_url)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                # Loading commits. With savepoints, that stays inside the outer transaction.
                with Session(connection, join_transaction_mode="create_savepoint") as session:
                    load_runbooks(session, read_folder(ROOT / "knowledge"))
                    yield session
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def gather(case: Case, session: Session | None) -> Material:
    recording = case.read_recording()
    source, window = RecordedSource(recording), Window.ending(recording.ended_at)
    items = collect_all(source, window, recording.metrics)
    runbooks = collect_runbooks(session, case.report, items) if session else []
    by_rules = diagnose_by_rules(source, window)
    return Material(case, items, runbooks, by_rules, len(source.misses))


def answer_case(
    configuration: Configuration,
    material: Material,
    label: Label,
    repeat: int,
    model: ModelProvider | None,
) -> Run:
    case = material.case
    if configuration is Configuration.RULES:
        cause = material.by_rules
        outcome = Outcome.UNKNOWN if cause is Cause.UNKNOWN else Outcome.SUPPORTED
        right = is_right(label, cause, outcome)
        return Run(
            configuration=configuration,
            case=case.id,
            repeat=repeat,
            cause=cause,
            outcome=outcome,
            right=right,
            misses=material.misses,
        )

    if model is None:
        raise ValueError(f"{configuration} needs a model.")
    items = material.items
    if configuration is Configuration.FULL:
        items = items + material.runbooks
    attempts: list[Attempt] = []
    deadline = time.monotonic() + WORKING_TIME.total_seconds()
    try:
        answer = diagnose(
            model, case.report, items, lambda: deadline - time.monotonic(), attempts.append
        )
    except LimitReachedError:
        answer = None  # Sentinel would have had no answer either
    cause = answer.causes[0].cause if answer else None
    outcome = judge(answer, items) if answer else None
    return Run(
        configuration=configuration,
        case=case.id,
        repeat=repeat,
        cause=cause,
        outcome=outcome,
        right=is_right(label, cause, outcome),
        misses=material.misses,
        answer=answer,
        refused=[attempt.refused for attempt in attempts if attempt.refused],
        input_tokens=sum(attempt.input_tokens for attempt in attempts),
        output_tokens=sum(attempt.output_tokens for attempt in attempts),
        milliseconds=sum(attempt.milliseconds for attempt in attempts),
        cost_usd=float(sum(attempt.cost_usd for attempt in attempts)),
    )


def run_all(
    configurations: Sequence[Configuration],
    materials: Sequence[Material],
    labels: dict[str, Label],
    repeats: int,
    model: ModelProvider | None,
    show: Callable[[Run], None],
) -> list[Run]:
    """Ask everything once in each repeat, in a new order each time.

    An answer can depend on what the model was asked just before. In a fixed order every repeat
    was the same, which hid that. The orders themselves are the same in every evaluation.
    """
    runs: list[Run] = []
    for repeat in range(1, repeats + 1):
        questions = [(m, configuration) for m in materials for configuration in configurations]
        Random(repeat).shuffle(questions)  # noqa: S311, because nothing here is a secret
        for material, configuration in questions:
            run = answer_case(configuration, material, labels[material.case.id], repeat, model)
            show(run)
            runs.append(run)
    return runs


def refuse_to_start(split: Split, commit: str, results: Path = RESULTS) -> str | None:
    """The held-out cases are only worth something the first time."""
    if split is Split.DEVELOPMENT:
        return None
    if used := sorted(results.glob(f"*-{Split.HELD_OUT}.json")):
        return f"The held-out cases have been used already: {used[0].name}."
    if commit == "unknown" or commit.endswith("-dirty"):
        return "Commit everything first, so that the final result belongs to a known version."
    if missing := [c.id for c in load_cases(split) if not c.recording_path.exists()]:
        return f"Not recorded yet: {', '.join(missing)}."
    return None


def main() -> None:
    parser = argparse.ArgumentParser(prog="evals/run.sh", description=__doc__)
    parser.add_argument("--split", type=Split, choices=list(Split), default=Split.DEVELOPMENT)
    parser.add_argument("--repeats", type=int, choices=[1, 3, 5], default=1)
    parser.add_argument(
        "--only", type=Configuration, choices=list(Configuration), nargs="+", metavar="NAME"
    )
    arguments = parser.parse_args()
    configurations: list[Configuration] = arguments.only or list(Configuration)
    commit = environ.get("EVALS_COMMIT", "unknown")
    if reason := refuse_to_start(arguments.split, commit):
        sys.exit(reason)

    about = About(
        split=arguments.split,
        repeats=arguments.repeats,
        started_at=datetime.now(UTC).replace(microsecond=0),
        commit=commit,
    )
    cases, labels = load_cases(arguments.split), load_labels()
    if Configuration.FULL in configurations:
        settings = Settings()  # pyright: ignore[reportCallIssue]
        # The transaction ends before the model is asked, which can take minutes.
        with temporary_runbooks(settings.database_url.get_secret_value()) as session:
            materials = [gather(case, session) for case in cases]
    else:
        materials = [gather(case, None) for case in cases]

    def show(run: Run) -> None:
        verdict = "right" if run.right else "WRONG"
        print(
            f"{run.repeat} {run.case} {run.configuration}: {run.cause} ({run.outcome}) {verdict}",
            file=sys.stderr,
            flush=True,
        )

    if configurations == [Configuration.RULES]:
        runs = run_all(configurations, materials, labels, arguments.repeats, None, show)
    else:
        llm = ModelSettings()
        with open_model(llm) as model, httpx2.Client(base_url=llm.ollama_url) as ollama:
            try:
                about.model = model.model
                if not model.external:  # a provider elsewhere does not say what it runs
                    about.context_tokens = llm.llm_context_tokens
                    about.model_digest, about.ollama = _identify(ollama, llm.llm_model)
                runs = run_all(configurations, materials, labels, arguments.repeats, model, show)
            except (httpx2.HTTPError, ModelUnavailableError) as error:
                # Counting this as a wrong answer would blame the model for a broken connection.
                sys.exit(f"Stopped, and nothing was saved: {error}")

    results = Results(about=about, runs=runs)
    text = describe(about.model_dump(mode="json"), runs, labels)
    RESULTS.mkdir(exist_ok=True)
    path = RESULTS / f"{about.started_at:%Y-%m-%dT%H%M%SZ}-{about.split}.json"
    path.write_text(results.model_dump_json(indent=1) + "\n")
    path.with_suffix(".md").write_text(text)
    print(text)
    print(f"Saved evals/results/{path.name} and the same table as .md", file=sys.stderr)


def _identify(ollama: httpx2.Client, name: str) -> tuple[str, str]:
    """A model's name can later point to different weights. Its digest cannot."""
    version = ollama.get("/api/version").raise_for_status().json()["version"]
    for model in ollama.get("/api/tags").raise_for_status().json()["models"]:
        if model["name"] == name:
            return model["digest"], version
    raise ModelUnavailableError(f"The AI model {name} is not installed.")


if __name__ == "__main__":
    main()
