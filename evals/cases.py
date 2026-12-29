"""Reads the cases, their recordings and the right answers.

Only `Case.report` and the evidence may reach a model. `setup` and the labels are for people and
for the scorer.
"""

import tomllib
from enum import StrEnum
from pathlib import Path
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from sentinel.evidence.recording import Recording
from sentinel.investigations.causes import Cause

ROOT = Path(__file__).parents[1]
FOLDER = ROOT / "evals"


class Split(StrEnum):
    DEVELOPMENT = "development"
    HELD_OUT = "held-out"


class Case(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    split: Split
    title: str
    description: str
    setup: str
    at: AwareDatetime | None = None
    recording: Path | None = None  # only for a recording that is kept somewhere else

    @property
    def report(self) -> str:
        """The same text that an investigation of a real incident starts with."""
        return f"{self.title}\n{self.description}"

    @property
    def recording_path(self) -> Path:
        return ROOT / self.recording if self.recording else FOLDER / f"recordings/{self.id}.json"

    def read_recording(self) -> Recording:
        return Recording.model_validate_json(self.recording_path.read_text())


class Label(BaseModel):
    """The right answer. `none` means that nothing is wrong, so there is no cause to find."""

    model_config = ConfigDict(extra="forbid")

    cause: Cause | Literal["none"]
    also_accept: list[Cause]
    why: str = Field(min_length=1)


def load_cases(split: Split | None = None) -> list[Case]:
    rows = tomllib.loads((FOLDER / "cases.toml").read_text())["cases"]
    cases = [Case.model_validate(row) for row in rows]
    return [case for case in cases if split in (None, case.split)]


def load_labels() -> dict[str, Label]:
    rows = tomllib.loads((FOLDER / "answers.toml").read_text())
    return {case_id: Label.model_validate(row) for case_id, row in rows.items()}
