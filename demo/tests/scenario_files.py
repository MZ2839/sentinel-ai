"""Reads the scenario definitions in the repository's `scenarios/` folder."""

import tomllib
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, TypeAdapter

FOLDER = Path(__file__).parents[2] / "scenarios"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Condition(_Strict):
    description: str
    source: Literal["prometheus", "loki"]
    query: str
    above: float | None = None
    below: float | None = None

    def holds(self, value: float | None) -> bool:
        """A query that finds nothing never satisfies a condition."""
        return (
            value is not None
            and (self.above is None or value > self.above)
            and (self.below is None or value < self.below)
        )


class Ticket(_Strict):
    title: str
    description: str
    severity: Literal["p1", "p2", "p3", "p4"]


class Answer(_Strict):
    cause_code: str
    root_cause: str
    remediation: str


class Scenario(_Strict):
    id: str
    family: str
    ticket: Ticket
    answer: Answer
    symptoms: list[Condition]


def load_baseline() -> list[Condition]:
    data = tomllib.loads((FOLDER / "baseline.toml").read_text())
    return TypeAdapter(list[Condition]).validate_python(data["conditions"])


def load_scenarios() -> list[Scenario]:
    return [
        Scenario.model_validate(tomllib.loads(path.read_text()))
        for path in sorted(FOLDER.glob("kp-*.toml"))
    ]
