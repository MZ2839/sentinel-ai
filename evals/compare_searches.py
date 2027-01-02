"""Compares three ways to search the runbooks. evals/retrieval/README.md explains it. To run it:

docker compose run --rm --entrypoint python evals -m evals.compare_searches

It needs Ollama with the embedding model: ollama pull embeddinggemma
"""

import sys
import tomllib
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from enum import StrEnum
from os import environ
from pathlib import Path
from typing import Literal, NamedTuple
from uuid import UUID

import httpx2
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from evals.cases import FOLDER, ROOT, Split, load_cases, load_labels
from evals.run import RESULTS, temporary_runbooks
from evals.scoring import compare
from sentinel.core.config import ModelSettings, Settings
from sentinel.evidence.collect import collect_all
from sentinel.evidence.items import Window
from sentinel.evidence.recording import RecordedSource
from sentinel.evidence.runbooks import search_words
from sentinel.investigations.causes import Cause
from sentinel.knowledge.models import DocumentChunk, DocumentStatus, KnowledgeDocument
from sentinel.knowledge.search import RunbookSection, choose_sections, rank_by_keyword

EMBEDDING_MODEL = "embeddinggemma"
# Reciprocal Rank Fusion: how little the first places count for more than the next ones. This is
# the value from the paper that introduced it, and it was not tuned here.
FUSION_CONSTANT = 60
FIRST = 3
MORE_NEEDED = 6  # written in the README before any result

# The runbook that the right response to each fault needs. The same as in test_runbook_search.py.
NEEDED = {
    Cause.WORKER_PAUSED: "notifier-pausing",
    Cause.MALFORMED_MESSAGE: "notifier-bad-messages",
    Cause.TRAFFIC_SURGE: "notifier-capacity",
    Cause.DATABASE_CONNECTIONS_EXHAUSTED: "bookings-api-restarting",
    Cause.DEPENDENCY_TIMEOUT: "address-lookup-supplier",
}


class Method(StrEnum):
    KEYWORD = "keyword"
    VECTOR = "vector"
    HYBRID = "hybrid"


class Group(StrEnum):
    SAME = "same words"
    OTHER = "other words"
    INCIDENT = "incidents"


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str
    words: Literal["same", "other"]
    runbook: str
    section: str


class Search(NamedTuple):
    """Something to search for, and what should be found."""

    id: str
    group: Group
    words: str
    runbook: str
    section: str | None  # None for incidents, which need the whole runbook


class Found(BaseModel):
    method: Method
    search: str
    group: Group
    place: int | None  # of the needed runbook, or None if it was not returned
    section: bool | None

    @property
    def in_first(self) -> bool:
        return self.place is not None and self.place <= FIRST


def load_questions() -> list[Question]:
    rows = tomllib.loads((FOLDER / "retrieval" / "questions.toml").read_text())["questions"]
    return [Question.model_validate(row) for row in rows]


def load_searches() -> list[Search]:
    questions = [
        Search(
            f"q{number:02}",
            Group.SAME if each.words == "same" else Group.OTHER,
            each.question,
            each.runbook,
            each.section,
        )
        for number, each in enumerate(load_questions(), start=1)
    ]
    labels = load_labels()
    incidents: list[Search] = []
    for case in load_cases(Split.DEVELOPMENT):
        cause = labels[case.id].cause
        if cause != "none":
            recording = case.read_recording()
            window = Window.ending(recording.ended_at)
            items = collect_all(RecordedSource(recording), window, recording.metrics)
            words = search_words(case.report, items)
            incidents.append(Search(case.id, Group.INCIDENT, words, NEEDED[cause], None))
    return questions + incidents


def embed(client: httpx2.Client, texts: Sequence[str]) -> list[list[float]]:
    """Every vector has length 1, so multiplying two of them gives their cosine similarity."""
    # Refuse a text that is too long. Losing the end of it would be hidden.
    body = {"model": EMBEDDING_MODEL, "input": list(texts), "truncate": False}
    reply = client.post("/api/embed", json=body, timeout=120).raise_for_status().json()
    vectors: list[list[float]] = reply["embeddings"]
    if len(vectors) != len(texts):
        raise ValueError("The embedding model did not return one vector for each text.")
    return vectors


# The model was trained with these words in front. Ollama does not add them.
def as_query(words: str) -> str:
    return f"task: search result | query: {words}"


def as_document(section: RunbookSection) -> str:
    return f"title: {section.heading} | text: {section.content}"


def rank_by_vector(
    query: Sequence[float], sections: Mapping[UUID, Sequence[float]]
) -> list[tuple[UUID, float]]:
    """Compare with every section. An index would only be faster, and only with far more of them."""
    scores = {
        key: sum(a * b for a, b in zip(query, vector, strict=True))
        for key, vector in sections.items()
    }
    return sorted(scores.items(), key=lambda pair: -pair[1])


def fuse(rankings: Sequence[Sequence[UUID]]) -> list[tuple[UUID, float]]:
    """Add 1 / (constant + place) over the lists. Only places count, because scores of different
    methods cannot be compared."""
    scores: dict[UUID, float] = {}
    for ranking in rankings:
        for place, key in enumerate(ranking, start=1):
            scores[key] = scores.get(key, 0.0) + 1 / (FUSION_CONSTANT + place)
    return sorted(scores.items(), key=lambda pair: -pair[1])


def look_up(search: Search, method: Method, ranked: Sequence[RunbookSection]) -> Found:
    """Judge what Sentinel would really be given, which is a few sections of a few runbooks."""
    returned = choose_sections(ranked)
    runbooks = list(dict.fromkeys(section.slug for section in returned))
    place = runbooks.index(search.runbook) + 1 if search.runbook in runbooks else None
    section = None
    if search.section is not None:
        section = any(
            each.slug == search.runbook and each.heading.endswith(f": {search.section}")
            for each in returned
        )
    return Found(method=method, search=search.id, group=search.group, place=place, section=section)


def current_sections(session: Session) -> list[RunbookSection]:
    rows = session.execute(
        select(
            DocumentChunk.id,
            KnowledgeDocument.slug,
            KnowledgeDocument.version,
            DocumentChunk.heading,
            DocumentChunk.content,
        )
        .join(DocumentChunk, DocumentChunk.document_id == KnowledgeDocument.id)
        .where(KnowledgeDocument.status == DocumentStatus.CURRENT)
        .order_by(KnowledgeDocument.slug, DocumentChunk.position)
    )
    return [RunbookSection(*row, score=0) for row in rows]


def run(session: Session, client: httpx2.Client, searches: Sequence[Search]) -> list[Found]:
    sections = {section.chunk_id: section for section in current_sections(session)}
    vectors = dict(
        zip(sections, embed(client, [as_document(s) for s in sections.values()]), strict=True)
    )
    queries = embed(client, [as_query(search.words) for search in searches])

    def named(ranked: Sequence[tuple[UUID, float]]) -> list[RunbookSection]:
        return [sections[key]._replace(score=score) for key, score in ranked]

    found: list[Found] = []
    for search, query in zip(searches, queries, strict=True):
        keyword = rank_by_keyword(session, search.words)
        vector = rank_by_vector(query, vectors)
        hybrid = fuse([[each.chunk_id for each in keyword], [key for key, _ in vector]])
        found += [
            look_up(search, Method.KEYWORD, keyword),
            look_up(search, Method.VECTOR, named(vector)),
            look_up(search, Method.HYBRID, named(hybrid)),
        ]
    return found


def replaces_keyword(found: Sequence[Found], method: Method) -> bool:
    """The rule in the README. It was written before any result."""
    keyword = {each.search: each for each in found if each.method is Method.KEYWORD}
    other = {each.search: each for each in found if each.method is method}
    more = sum(each.in_first for each in other.values()) - sum(
        each.in_first for each in keyword.values()
    )
    lost = any(
        each.group is Group.INCIDENT and each.place and other[name].place is None
        for name, each in keyword.items()
    )
    return more >= MORE_NEEDED and not lost


def describe(about: Mapping[str, object], found: Sequence[Found]) -> str:
    lines = ["# Comparing ways to search the runbooks", ""]
    lines += [f"- {key.replace('_', ' ')}: {value}" for key, value in about.items()]
    lines += [
        "",
        f"| Questions | Method | In the first {FIRST} | Returned | Section returned | MRR |",
        "|---|---|---|---|---|---|",
    ]
    for name, group in [*((g, [g]) for g in Group), ("**all**", list(Group))]:
        for method in Method:
            some = [each for each in found if each.method is method and each.group in group]
            sections = [each.section for each in some if each.section is not None]
            cells = [
                name,
                method,
                f"{sum(each.in_first for each in some)} of {len(some)}",
                sum(each.place is not None for each in some),
                f"{sum(sections)} of {len(sections)}" if sections else "",
                f"{sum(1 / each.place for each in some if each.place) / len(some):.2f}",
            ]
            lines.append(f"| {' | '.join(map(str, cells))} |")

    first = {
        method: {each.search: each.in_first for each in found if each.method is method}
        for method in Method
    }
    lines += [
        "",
        "| Instead of keyword | Only it had it in the first three | Only keyword did | p |"
        " Replaces keyword by the rule |",
        "|---|---|---|---|---|",
    ]
    for method in (Method.VECTOR, Method.HYBRID):
        pair = compare(first[method], first[Method.KEYWORD])
        verdict = "**Yes**" if replaces_keyword(found, method) else "**No**"
        cells = [method, pair.only_first, pair.only_second, f"{pair.p_value:.2f}", verdict]
        lines.append(f"| {' | '.join(map(str, cells))} |")

    lines += ["", f"| Search | Questions | {' | '.join(Method)} |", "|---|---|---|---|---|"]
    places = {(each.search, each.method): each.place or "not returned" for each in found}
    for search, group in dict.fromkeys((each.search, each.group) for each in found):
        cells = [search, group, *(places[search, method] for method in Method)]
        lines.append(f"| {' | '.join(map(str, cells))} |")
    return "\n".join(lines) + "\n"


class Results(BaseModel):
    about: dict[str, str | int]
    found: list[Found]


def main() -> None:
    settings = Settings()  # pyright: ignore[reportCallIssue]
    began = datetime.now(UTC)
    with (
        temporary_runbooks(settings.database_url.get_secret_value()) as session,
        httpx2.Client(base_url=ModelSettings().ollama_url) as client,
    ):
        try:
            found = run(session, client, load_searches())
        except httpx2.HTTPError as error:
            sys.exit(f"Ollama did not answer: {error}\nIs {EMBEDDING_MODEL} installed?")
    about: dict[str, str | int] = {
        "note": "Runbooks of a simulated company, with questions by the same author.",
        "started_at": began.isoformat(timespec="seconds"),
        "commit": environ.get("EVALS_COMMIT", "unknown"),
        "embedding_model": EMBEDDING_MODEL,
        "fusion_constant": FUSION_CONSTANT,
    }
    path = RESULTS / f"{began:%Y-%m-%dT%H%M%SZ}-retrieval"
    text = describe(about, found)
    _save(path.with_suffix(".json"), Results(about=about, found=found).model_dump_json(indent=1))
    _save(path.with_suffix(".md"), text)
    print(text)


def _save(path: Path, text: str) -> None:
    path.write_text(text)
    print(f"Saved {path.relative_to(ROOT)}", file=sys.stderr)


if __name__ == "__main__":
    main()
