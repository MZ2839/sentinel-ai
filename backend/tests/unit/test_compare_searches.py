"""Checks the arithmetic and the questions. No search is run, so nothing here gives a score away."""

import json
from uuid import UUID

import httpx2
import pytest

from evals.cases import ROOT
from evals.compare_searches import (
    FUSION_CONSTANT,
    NEEDED,
    Found,
    Group,
    Method,
    Search,
    describe,
    embed,
    fuse,
    load_questions,
    load_searches,
    look_up,
    rank_by_vector,
    replaces_keyword,
)
from sentinel.knowledge.documents import read_folder
from sentinel.knowledge.models import DocumentStatus
from sentinel.knowledge.search import MAX_RUNBOOKS, RunbookSection

A, B, C = (UUID(int=number) for number in (1, 2, 3))
RUNBOOKS = {
    runbook.slug: {section.heading for section in runbook.sections}
    for runbook in read_folder(ROOT / "knowledge")
    if runbook.details.status is DocumentStatus.CURRENT
}


def test_every_question_has_an_answer_that_can_be_found() -> None:
    for each in load_questions():
        headings = RUNBOOKS[each.runbook]
        assert any(heading.endswith(f": {each.section}") for heading in headings), each.question


def test_each_useful_runbook_has_one_question_of_each_kind() -> None:
    kinds = sorted((each.runbook, each.words) for each in load_questions())
    useful = sorted(RUNBOOKS.keys() - {"notifier-emails-stopped", "bookings-api-first-aid"})
    assert kinds == [(slug, words) for slug in useful for words in ("other", "same")]


def test_incidents_are_searched_as_sentinel_does_and_none_is_held_out() -> None:
    incidents = [each for each in load_searches() if each.group is Group.INCIDENT]
    assert len(incidents) == 14
    assert all(each.id.startswith("dev-") for each in incidents)
    for each in incidents:
        about_emails = each.runbook.startswith("notifier-")
        assert ("Notifications waiting in the queue" in each.words) == about_emails, each.id
    assert set(NEEDED.values()) <= RUNBOOKS.keys()


def test_the_closest_vector_is_first() -> None:
    ranked = rank_by_vector([1.0, 0.0], {A: [0.0, 1.0], B: [0.8, 0.6], C: [-1.0, 0.0]})
    assert ranked == [(B, 0.8), (A, 0.0), (C, -1.0)]


def test_fusing_rewards_what_both_lists_have() -> None:
    fused = fuse([[A, B], [C, B]])
    assert [key for key, _ in fused] == [B, A, C]
    assert dict(fused)[B] == pytest.approx(2 / (FUSION_CONSTANT + 2))
    assert dict(fused)[A] == pytest.approx(1 / (FUSION_CONSTANT + 1))


def section(slug: str, heading: str = "Title: Part") -> RunbookSection:
    return RunbookSection(A, slug, 1, heading, "text", 1.0)


def test_a_place_counts_runbooks_and_not_sections() -> None:
    search = Search("q", Group.SAME, "words", "needed", "Part")
    ranked = [section("first"), section("first"), section("needed", "Title: Other")]
    found = look_up(search, Method.KEYWORD, ranked)
    assert (found.place, found.section) == (2, False)
    assert look_up(search, Method.KEYWORD, [section("needed")]).section is True


def test_a_runbook_that_would_not_be_returned_was_not_found() -> None:
    search = Search("q", Group.SAME, "words", "needed", "Part")
    ranked = [*(section(f"other-{n}") for n in range(MAX_RUNBOOKS)), section("needed")]
    found = look_up(search, Method.KEYWORD, ranked)
    assert (found.place, found.section, found.in_first) == (None, False, False)


def places(method: Method, group: Group, *found: int | None) -> list[Found]:
    return [
        Found(method=method, search=f"{group}-{n}", group=group, place=place, section=None)
        for n, place in enumerate(found)
    ]


@pytest.mark.parametrize(
    ("questions", "incident", "expected"),
    [
        ([1, 1, 2, 2, 3, 3], 6, True),
        ([1, 1, 2, 2, 3, 4], 6, False),  # only five more
        ([1, 1, 1, 1, 1, 1], None, False),  # six more, but it lost an incident
    ],
)
def test_the_rule_for_replacing_keyword_search(
    questions: list[int | None], incident: int | None, expected: bool
) -> None:
    found = [
        *places(Method.KEYWORD, Group.OTHER, None, None, None, 4, 5, 6),
        *places(Method.KEYWORD, Group.INCIDENT, 5),
        *places(Method.VECTOR, Group.OTHER, *questions),
        *places(Method.VECTOR, Group.INCIDENT, incident),
    ]
    assert replaces_keyword(found, Method.VECTOR) is expected


def test_the_tables_show_every_search_and_the_verdict() -> None:
    found = [
        each
        for method, place in ((Method.KEYWORD, None), (Method.VECTOR, 1), (Method.HYBRID, 2))
        for group in Group
        for each in places(method, group, place)
    ]
    text = describe({"note": "Simulated."}, found)
    assert "| **all** | vector | 3 of 3 | 3 |  | 1.00 |" in text
    assert "| **all** | hybrid | 3 of 3 | 3 |  | 0.50 |" in text
    assert "| vector | 3 | 0 | 0.25 | **No** |" in text
    assert "| incidents-0 | incidents | not returned | 1 | 2 |" in text


def test_texts_are_never_cut_short_without_a_word() -> None:
    asked: list[dict[str, object]] = []

    def reply(request: httpx2.Request) -> httpx2.Response:
        asked.append(json.loads(request.content))
        return httpx2.Response(200, json={"embeddings": [[1.0, 0.0]]})

    transport = httpx2.MockTransport(reply)
    with httpx2.Client(transport=transport, base_url="http://ollama") as client:
        assert embed(client, ["one"]) == [[1.0, 0.0]]
        assert asked[0]["truncate"] is False
        with pytest.raises(ValueError, match="one vector for each"):
            embed(client, ["one", "two"])
