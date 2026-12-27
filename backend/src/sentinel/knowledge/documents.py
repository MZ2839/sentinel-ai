"""Reads runbooks from Markdown files. Nothing here uses the database.

A runbook starts with a few `name: value` lines between two `---` lines. Each `##` heading then
starts a section.
"""

import hashlib
from pathlib import Path
from typing import NamedTuple

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from sentinel.core.errors import InvalidRunbookError
from sentinel.knowledge.models import DocumentStatus

# About 500 tokens. A longer section would crowd out other evidence in a prompt.
MAX_SECTION_LENGTH = 2_000


class Section(NamedTuple):
    heading: str
    content: str


class Details(BaseModel):
    """The lines at the top of the file."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    service: str | None = None
    version: int = Field(ge=1)
    status: DocumentStatus = DocumentStatus.CURRENT


class Runbook(NamedTuple):
    slug: str
    details: Details
    sections: list[Section]

    @property
    def content_hash(self) -> str:
        """Covers everything that can be quoted. Retiring a runbook does not change it."""
        parts = [self.details.title, *(part for section in self.sections for part in section)]
        return hashlib.sha256("\0".join(parts).encode()).hexdigest()


def read_folder(folder: Path) -> list[Runbook]:
    runbooks = [
        parse_runbook(path.stem, path.read_text(encoding="utf-8"))
        for path in sorted(folder.glob("*.md"))
        if path.name != "README.md"
    ]
    if not runbooks:
        # Loading retires whatever is missing, so a mistyped path must not look like an empty set.
        raise InvalidRunbookError(f"There are no runbooks in {folder}.")
    return runbooks


def parse_runbook(slug: str, text: str) -> Runbook:
    start, marker, rest = text.partition("---\n")
    top, end_marker, body = rest.partition("\n---\n")
    if start or not marker or not end_marker:
        raise InvalidRunbookError(f"{slug}: the file must start with details between --- lines.")
    try:
        pairs = [line.split(":", 1) for line in top.splitlines() if line.strip()]
        details = Details.model_validate({name.strip(): value.strip() for name, value in pairs})
    except ValidationError as error:
        problems = "; ".join(f"{e['loc'][0]}: {e['msg']}" for e in error.errors())
        raise InvalidRunbookError(f"{slug}: {problems}") from error
    except ValueError as error:
        raise InvalidRunbookError(f"{slug}: each detail must be written as name: value.") from error

    sections = _split(details.title, body)
    if not sections:
        raise InvalidRunbookError(f"{slug}: the runbook is empty.")
    for section in sections:
        if len(section.content) > MAX_SECTION_LENGTH:
            raise InvalidRunbookError(
                f"{slug}: '{section.heading}' is longer than {MAX_SECTION_LENGTH:,} characters."
                " Split it with another ## heading."
            )
    return Runbook(slug, details, sections)


def _split(title: str, body: str) -> list[Section]:
    """Split at each `##` heading. The title is repeated so that a section makes sense alone."""
    found: list[tuple[str, list[str]]] = [(title, [])]
    in_code = False
    for line in body.splitlines():
        if line.startswith("```"):
            in_code = not in_code
        if line.startswith("## ") and not in_code:
            found.append((f"{title}: {line.removeprefix('## ').strip()}", []))
        else:
            found[-1][1].append(line)
    sections = [Section(heading, "\n".join(lines).strip()) for heading, lines in found]
    return [section for section in sections if section.content]
