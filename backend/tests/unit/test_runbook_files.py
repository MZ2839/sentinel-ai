import re
import tomllib
from pathlib import Path

import pytest

from sentinel.core.errors import InvalidRunbookError
from sentinel.knowledge.documents import MAX_SECTION_LENGTH, parse_runbook, read_folder

ROOT = Path(__file__).parents[3]
TOP = "---\ntitle: Pumps\nversion: 3\n---\n"


def test_each_heading_starts_a_section_that_makes_sense_alone() -> None:
    runbook = parse_runbook(
        "pumps", TOP + "\nAbout.\n\n## Priming\n\nFill it.\n\n### Detail\n\nSlowly.\n"
    )
    assert (runbook.details.version, runbook.details.service) == (3, None)
    assert [tuple(section) for section in runbook.sections] == [
        ("Pumps", "About."),
        ("Pumps: Priming", "Fill it.\n\n### Detail\n\nSlowly."),
    ]


def test_a_comment_in_a_code_block_is_not_a_heading() -> None:
    [section] = parse_runbook("pumps", TOP + "```\n## not a heading\nstart\n```\n").sections
    assert "## not a heading" in section.content


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("Just text.", "must start with details"),
        ("---\ntitle: Pumps\nversion: 1\n", "must start with details"),
        ("---\ntitle: Pumps\n---\nText.", "version"),
        ("---\ntitle: Pumps\nversion: 0\n---\nText.", "version"),
        ("---\ntitle: Pumps\nversion: 1\nstatus: old\n---\nText.", "status"),
        ("---\ntitle: Pumps\nversion: 1\nservise: x\n---\nText.", "servise"),
        ("---\ntitle: Pumps\nversion\n---\nText.", "name: value"),
        (TOP + "\n## Priming\n", "empty"),
        (TOP + "x" * (MAX_SECTION_LENGTH + 1), "longer than"),
    ],
)
def test_a_badly_written_runbook_is_refused_with_a_reason(text: str, problem: str) -> None:
    with pytest.raises(InvalidRunbookError, match=f"pumps: .*{problem}"):
        parse_runbook("pumps", text)


def test_the_hash_covers_what_can_be_quoted() -> None:
    original = parse_runbook("pumps", TOP + "Text.").content_hash
    retired = TOP.replace("version", "status: retired\nversion")
    assert parse_runbook("pumps", retired + "Text.").content_hash == original
    assert parse_runbook("pumps", TOP + "Other text.").content_hash != original
    assert parse_runbook("pumps", TOP.replace("Pumps", "Fans") + "Text.").content_hash != original


def test_an_empty_folder_is_a_mistake(tmp_path: Path) -> None:
    (tmp_path / "README.md").write_text("About this folder.")
    with pytest.raises(InvalidRunbookError, match="no runbooks"):
        read_folder(tmp_path)


def test_the_real_runbooks_do_not_give_away_the_answers() -> None:
    forbidden = ["simulat", "scenario", "inject", "kp-"]
    for path in (ROOT / "scenarios").glob("kp-*.toml"):
        forbidden.append(tomllib.loads(path.read_text())["answer"]["cause_code"])
    assert len(forbidden) > 4
    pattern = re.compile("|".join(forbidden), re.IGNORECASE)
    for runbook in read_folder(ROOT / "knowledge"):
        for section in runbook.sections:
            assert not pattern.search(f"{runbook.slug} {section.heading} {section.content}")
