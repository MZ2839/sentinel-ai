"""Turns results into tables that a person can read."""

from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from statistics import median
from typing import Any

from evals.cases import Label
from evals.scoring import Configuration, Run, compare, right_cases, rules_first, score


def describe(about: Mapping[str, Any], runs: Sequence[Run], labels: Mapping[str, Label]) -> str:
    runs = [*runs, *rules_first(runs)]
    by_configuration = {
        configuration: found
        for configuration in Configuration
        if (found := [run for run in runs if run.configuration is configuration])
    }
    cases = sorted({run.case for run in runs})
    faults = {case for case in cases if labels[case].cause != "none"}
    healthy = set(cases) - faults
    right = {name: right_cases(found) for name, found in by_configuration.items()}

    lines = [f"# Results: {about['split']} cases", "", str(about["note"]), ""]
    lines += [
        f"- {key.replace('_', ' ')}: {value}" for key, value in about.items() if key != "note"
    ]
    lines += [
        "",
        "| Configuration | Right | 95% interval | Faults | Nothing wrong |"
        " Single answers | Wrong but supported | No answer | Repeats differ | Median seconds |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for name, found in by_configuration.items():
        total = score(right[name], set(cases))
        low, high = total.interval
        cells = [
            name,
            total,
            f"{low:.0%} to {high:.0%}",
            score(right[name], faults) if faults else "none",
            score(right[name], healthy) if healthy else "none",
            f"{sum(run.right for run in found)} of {len(found)}",
            _count(found, lambda run: run.harmful),
            _count(found, lambda run: run.cause is None),
            sum(len({run.cause for run in found if run.case == case}) > 1 for case in cases),
            f"{median(run.milliseconds for run in found) / 1000:.1f}",
        ]
        lines.append(f"| {' | '.join(map(str, cells))} |")

    names = list(by_configuration)
    lines += ["", f"| Case | Right answer | {' | '.join(names)} |", "|---" * (len(names) + 2) + "|"]
    for case in cases:
        answers = [
            _most_common(found, case, right[name][case]) for name, found in by_configuration.items()
        ]
        lines.append(f"| {case} | {labels[case].cause} | {' | '.join(answers)} |")

    if Configuration.FULL in right and len(right) > 1:
        lines += [
            "",
            "| Compared | Only full was right | Only the other was right | p |",
            "|---|---|---|---|",
        ]
        for name in names:
            if name is not Configuration.FULL:
                pair = compare(right[Configuration.FULL], right[name])
                cells = [f"full and {name}", pair.only_first, pair.only_second]
                lines.append(f"| {' | '.join(map(str, cells))} | {pair.p_value:.2f} |")

    # These two are about the questions that were really asked.
    asked = [run for run in runs if run.configuration is not Configuration.RULES_FIRST]
    if cost := sum(run.cost_usd for run in asked):
        lines += ["", f"Estimated cost of all answers: US${cost:.2f}."]
    if misses := sum(run.misses for run in asked):
        lines += ["", f"**Evidence was asked for {misses} times that is not in the recordings.**"]
    return "\n".join(lines) + "\n"


def _count(runs: Sequence[Run], matches: Callable[[Run], bool]) -> int:
    """Count cases and not runs. One bad repeat is enough, because a person would have seen it."""
    return len({run.case for run in runs if matches(run)})


def _most_common(runs: Sequence[Run], case: str, right: bool) -> str:
    [(cause, outcome), _] = Counter(
        (run.cause, run.outcome) for run in runs if run.case == case
    ).most_common(1)[0]
    answer = f"{cause}, {outcome}" if cause else "no answer"
    return answer if right else f"**{answer}**"
