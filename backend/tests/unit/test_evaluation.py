"""Checks the cases and the scoring. No model is used, and nothing here says how good one is."""

import json
import re
import tomllib
from pathlib import Path

import pytest

from evals.cases import FOLDER, ROOT, Case, Label, Split, load_cases, load_labels
from evals.report import describe
from evals.rules import diagnose_by_rules
from evals.run import gather, refuse_to_start, run_all
from evals.scoring import (
    Comparison,
    Configuration,
    Run,
    Score,
    compare,
    is_right,
    right_cases,
    rules_first,
)
from sentinel.core.errors import ModelUnavailableError
from sentinel.evidence.items import EvidenceItem, EvidenceKind, Window
from sentinel.evidence.recording import RecordedSource, Recording
from sentinel.investigations.causes import Cause
from sentinel.investigations.diagnosis import Outcome
from sentinel.llm.scripted import ScriptedModel

DEVELOPMENT = load_cases(Split.DEVELOPMENT)
LABELS = load_labels()
PAUSED = Label(cause=Cause.WORKER_PAUSED, also_accept=[], why="It was paused.")
HEALTHY = Label(cause="none", also_accept=[], why="Nothing is wrong.")


def answer(cause: Cause = Cause.WORKER_PAUSED, supports: list[str] | None = None) -> str:
    proposal = {
        "explanation": "The evidence says so.",
        "cause": cause,
        "supports": supports if supports is not None else ["E1"],
        "contradicts": [],
    }
    return json.dumps({"causes": [proposal]})


def run(case: str, right: bool, repeat: int = 1, outcome: Outcome = Outcome.SUPPORTED) -> Run:
    return Run(
        configuration=Configuration.FULL,
        case=case,
        repeat=repeat,
        cause=Cause.WORKER_PAUSED,
        outcome=outcome,
        right=right,
        misses=0,
    )


# --- The cases ---


def test_every_case_has_one_answer_and_the_halves_are_equal() -> None:
    cases = load_cases()
    assert len({case.id for case in cases}) == len(cases)
    assert {case.id for case in cases} == set(LABELS)
    assert len(DEVELOPMENT) * 2 == len(cases)


def test_every_held_out_case_is_made_once() -> None:
    sessions = tomllib.loads((FOLDER / "cases.toml").read_text())["sessions"]
    steps = [step.split() for session in sessions for step in session["steps"]]
    assert {step[0] for step in steps} == {"wait", "start", "case", "repair", "reset"}
    made = [step[1] for step in steps if step[0] == "case" and not step[1].startswith("dev-")]
    assert sorted(made) == [case.id for case in load_cases(Split.HELD_OUT)]


@pytest.mark.parametrize("case", load_cases(), ids=lambda case: case.id)
def test_a_report_does_not_give_the_answer_away(case: Case) -> None:
    hints = r"kp-|fault|inject|scenario|simulat|pause|surge|queue|worker|crash|deleted"
    assert not re.search(hints, case.report, re.IGNORECASE)


@pytest.mark.parametrize("case", DEVELOPMENT, ids=lambda case: case.id)
def test_a_recording_is_complete_and_from_the_right_moment(case: Case) -> None:
    assert case.at is None or case.read_recording().ended_at == case.at
    assert gather(case, None).misses == 0


# --- What reaches the model ---


@pytest.mark.parametrize("case", DEVELOPMENT, ids=lambda case: case.id)
def test_the_model_sees_the_report_and_never_the_setup_or_the_label(case: Case) -> None:
    model = ScriptedModel(answer())
    run_all([Configuration.FULL], [gather(case, None)], LABELS, 1, model, lambda _: None)
    [prompt] = model.prompts
    assert case.report in prompt
    assert not re.search(r"kp-|inject|scenario|simulat|also_accept", prompt, re.IGNORECASE)
    for private in (case.id, case.setup.strip(), LABELS[case.id].why.strip()):
        assert private not in prompt


def test_only_the_full_configuration_sees_runbooks() -> None:
    runbook = EvidenceItem(EvidenceKind.RUNBOOK, "Runbook: pausing", "How to end a pause.")
    material = gather(DEVELOPMENT[0], None)._replace(runbooks=[runbook])
    model = ScriptedModel(answer(), answer())
    for configuration in (Configuration.NO_RUNBOOKS, Configuration.FULL):
        run_all([configuration], [material], LABELS, 1, model, lambda _: None)
    assert [runbook.content in prompt for prompt in model.prompts] == [False, True]


# --- Scoring ---


@pytest.mark.parametrize(
    ("label", "cause", "outcome", "right"),
    [
        (PAUSED, Cause.WORKER_PAUSED, Outcome.SUPPORTED, True),
        (PAUSED, Cause.WORKER_PAUSED, Outcome.UNSUPPORTED, True),  # right, though not acted on
        (PAUSED, Cause.WORKER_STOPPED, Outcome.SUPPORTED, False),
        (PAUSED, Cause.UNKNOWN, Outcome.UNKNOWN, False),
        (PAUSED, None, None, False),
        (HEALTHY, Cause.UNKNOWN, Outcome.UNKNOWN, True),
        (HEALTHY, Cause.WORKER_PAUSED, Outcome.UNSUPPORTED, True),
        (HEALTHY, Cause.WORKER_PAUSED, Outcome.SUPPORTED, False),
        (HEALTHY, None, None, False),
    ],
)
def test_what_counts_as_right(
    label: Label, cause: Cause | None, outcome: Outcome | None, right: bool
) -> None:
    assert is_right(label, cause, outcome) is right


def test_another_accepted_cause_is_right() -> None:
    label = PAUSED.model_copy(update={"also_accept": [Cause.WORKER_STOPPED]})
    assert is_right(label, Cause.WORKER_STOPPED, Outcome.SUPPORTED)


def test_only_a_supported_wrong_answer_is_harmful() -> None:
    assert run("a", right=False).harmful
    assert not run("a", right=False, outcome=Outcome.UNSUPPORTED).harmful
    assert not run("a", right=True).harmful


def test_repeats_do_not_count_as_more_cases() -> None:
    runs = [run("a", right, n) for n, right in enumerate([True, True, False])]
    runs += [run("b", right, n) for n, right in enumerate([True, False, False])]
    assert right_cases(runs) == {"a": True, "b": False}


@pytest.mark.parametrize(
    ("right", "cases", "low", "high"),
    [(16, 20, 0.58, 0.92), (48, 60, 0.68, 0.88), (10, 10, 0.72, 1.0), (0, 10, 0.0, 0.28)],
)
def test_the_interval_matches_published_values(
    right: int, cases: int, low: float, high: float
) -> None:
    assert Score(right, cases).interval == pytest.approx((low, high), abs=0.005)


def test_only_cases_that_differ_count_in_a_comparison() -> None:
    first = {"a": True, "b": True, "c": False, "d": True}
    second = {"a": True, "b": False, "c": True, "d": False}
    assert compare(first, second) == Comparison(only_first=2, only_second=1)


@pytest.mark.parametrize(
    ("only_first", "only_second", "p"), [(0, 0, 1.0), (3, 3, 1.0), (5, 0, 0.0625), (8, 1, 0.0391)]
)
def test_the_p_value_matches_the_exact_test(only_first: int, only_second: int, p: float) -> None:
    assert Comparison(only_first, only_second).p_value == pytest.approx(p, abs=0.0001)


# --- The rules ---


@pytest.mark.parametrize(
    ("recording", "cause"),
    [
        ("healthy", Cause.UNKNOWN),
        ("kp-q1", Cause.WORKER_PAUSED),
        ("kp-q2", Cause.MALFORMED_MESSAGE),
        ("kp-q3", Cause.TRAFFIC_SURGE),
    ],
)
def test_the_rules_know_the_plain_faults(recording: str, cause: Cause) -> None:
    path = ROOT / f"backend/tests/recordings/{recording}.json"
    found = Recording.model_validate_json(path.read_text())
    source = RecordedSource(found)
    assert diagnose_by_rules(source, Window.ending(found.ended_at)) is cause
    assert source.misses == []


@pytest.mark.parametrize("case_id", ["dev-04", "dev-06"])
def test_the_rules_blame_the_newest_fault_and_not_an_earlier_one(case_id: str) -> None:
    case = next(case for case in DEVELOPMENT if case.id == case_id)
    assert gather(case, None).by_rules == LABELS[case_id].cause


def test_the_rules_say_nothing_when_no_emails_are_waiting() -> None:
    path = ROOT / "backend/tests/recordings/kp-q1.json"
    found = Recording.model_validate_json(path.read_text())
    empty = {
        question: [point._replace(value=0) for point in points]
        for question, points in found.points.items()
        if question.endswith("queue_length")
    }
    assert len(empty) == 2
    source = RecordedSource(found.model_copy(update={"points": found.points | empty}))
    assert diagnose_by_rules(source, Window.ending(found.ended_at)) is Cause.UNKNOWN


# --- Running ---


def test_every_repeat_asks_everything_once_and_in_its_own_order() -> None:
    materials = [gather(case, None) for case in DEVELOPMENT]
    runs = run_all([Configuration.RULES], materials, LABELS, 3, None, lambda _: None)
    orders = [[run.case for run in runs if run.repeat == repeat] for repeat in (1, 2, 3)]
    assert all(sorted(order) == [case.id for case in DEVELOPMENT] for order in orders)
    assert len({tuple(order) for order in orders}) == 3
    again = run_all([Configuration.RULES], materials, LABELS, 3, None, lambda _: None)
    assert [run.case for run in again] == [run.case for run in runs]


def test_an_answer_that_is_never_accepted_is_recorded_as_no_answer() -> None:
    model = ScriptedModel(*[answer(supports=["E999"])] * 3)
    [found] = run_all(
        [Configuration.FULL], [gather(DEVELOPMENT[0], None)], LABELS, 1, model, lambda _: None
    )
    assert (found.cause, found.outcome, found.right) == (None, None, False)
    assert len(found.refused) == 3
    assert found.input_tokens == 300


def test_a_model_that_cannot_be_reached_is_not_scored_as_wrong() -> None:
    model = ScriptedModel(ModelUnavailableError("It is away."))
    with pytest.raises(ModelUnavailableError):
        run_all(
            [Configuration.FULL], [gather(DEVELOPMENT[0], None)], LABELS, 1, model, lambda _: None
        )


def test_the_report_shows_mistakes_and_missing_evidence() -> None:
    runs = [run("dev-02", True), run("dev-05", False)]
    runs[1].misses = 2
    text = describe({"split": "development", "note": "Simulated."}, runs, LABELS)
    assert "| full | 1 of 2 | 9% to 91% | 1 of 2 | none | 1 of 2 | 1 | 0 | 0 |" in text
    assert "| dev-05 | malformed_message | **worker_paused, supported** |" in text
    assert "asked for 2 times" in text


def test_rules_first_asks_the_model_only_when_no_rule_fits() -> None:
    def by_rules(case: str, cause: Cause, repeat: int = 1) -> Run:
        update = {"configuration": Configuration.RULES, "cause": cause}
        return run(case, cause is not Cause.UNKNOWN, repeat).model_copy(update=update)

    runs = [
        by_rules("dev-02", Cause.MALFORMED_MESSAGE),
        run("dev-02", False).model_copy(update={"cost_usd": 0.5}),  # a rule fits, so it is unused
        by_rules("dev-05", Cause.UNKNOWN),
        run("dev-05", True),
        by_rules("dev-05", Cause.MALFORMED_MESSAGE, repeat=2),
        run("dev-05", False, repeat=2),
    ]
    found = rules_first(runs)
    assert {each.configuration for each in found} == {Configuration.RULES_FIRST}
    assert [each.cause for each in found] == [
        Cause.MALFORMED_MESSAGE,
        Cause.WORKER_PAUSED,
        Cause.MALFORMED_MESSAGE,
    ]
    assert all(each.right for each in found)

    text = describe({"split": "development", "note": "Simulated."}, runs, LABELS)
    assert "| rules-first | 2 of 2 |" in text
    assert "US$0.50" in text  # and not counted a second time


def test_rules_first_needs_both() -> None:
    assert rules_first([run("dev-02", True)]) == []


def test_the_held_out_cases_can_only_be_used_once(tmp_path: Path) -> None:
    assert refuse_to_start(Split.DEVELOPMENT, "abc-dirty", tmp_path) is None
    assert "Commit" in str(refuse_to_start(Split.HELD_OUT, "abc-dirty", tmp_path))
    (tmp_path / "2027-01-01T000000Z-held-out.json").touch()
    assert "used already" in str(refuse_to_start(Split.HELD_OUT, "abc", tmp_path))
    assert refuse_to_start(Split.DEVELOPMENT, "abc", tmp_path) is None
