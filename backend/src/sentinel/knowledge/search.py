"""Finds runbook sections by keyword, with PostgreSQL's full-text search."""

from collections.abc import Iterable
from typing import NamedTuple
from uuid import UUID

from sqlalchemy import Text, case, cast, func, select
from sqlalchemy.dialects.postgresql import TSQUERY
from sqlalchemy.dialects.postgresql.ext import plainto_tsquery
from sqlalchemy.orm import Session

from sentinel.knowledge.models import DocumentChunk, DocumentStatus, KnowledgeDocument

# A runbook that is not found can never be cited, and an extra one costs about 100 tokens. Without
# the second limit, one runbook about replying to customers took nearly every place.
MAX_RUNBOOKS = 6
SECTIONS_EACH = 2
# A preference and not a filter, because the person reporting may name the wrong service.
SAME_SERVICE_BOOST = 2.0
# Divides by the logarithm of the length. Otherwise long sections win by having more words.
LENGTH_NORMALISATION = 1


class RunbookSection(NamedTuple):
    chunk_id: UUID
    slug: str
    version: int
    heading: str
    content: str
    score: float  # only for comparing results of one search. It is not a probability.


def search_runbooks(
    session: Session, words: str, service_id: UUID | None = None
) -> list[RunbookSection]:
    """Return the best sections of the best runbooks. `words` is plain text, never a query."""
    return choose_sections(rank_by_keyword(session, words, service_id))


def rank_by_keyword(
    session: Session, words: str, service_id: UUID | None = None
) -> list[RunbookSection]:
    """Return every section that shares a word, best first."""
    # plainto_tsquery treats everything as ordinary words, but needs all of them to match, and an
    # incident report never matches completely. Its result is safe to change from "and" to "or".
    every_word = cast(plainto_tsquery("english", words), Text)
    any_word = cast(func.replace(every_word, "&", "|"), TSQUERY)
    score = func.ts_rank(DocumentChunk.search_text, any_word, LENGTH_NORMALISATION) * case(
        (KnowledgeDocument.service_id == service_id, SAME_SERVICE_BOOST), else_=1.0
    )
    rows = session.execute(
        select(
            DocumentChunk.id,
            KnowledgeDocument.slug,
            KnowledgeDocument.version,
            DocumentChunk.heading,
            DocumentChunk.content,
            score,
        )
        .join(DocumentChunk, DocumentChunk.document_id == KnowledgeDocument.id)
        .where(
            KnowledgeDocument.status == DocumentStatus.CURRENT,
            DocumentChunk.search_text.bool_op("@@")(any_word),
        )
        # The last two make the order the same every time when scores are equal.
        .order_by(score.desc(), KnowledgeDocument.slug, DocumentChunk.position)
    )
    return [RunbookSection(*row) for row in rows]


def choose_sections(ranked: Iterable[RunbookSection]) -> list[RunbookSection]:
    """Keep a few sections of each of the best runbooks.

    There are only a few dozen sections, so they can be grouped here and not in SQL.
    """
    best: dict[str, list[RunbookSection]] = {}
    for section in ranked:
        best.setdefault(section.slug, []).append(section)
    return [s for sections in list(best.values())[:MAX_RUNBOOKS] for s in sections[:SECTIONS_EACH]]
