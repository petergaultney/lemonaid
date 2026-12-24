"""What a lemon does in its brief's threads: `brief ask`, `brief reply` and `brief settle`."""

import argparse
from pathlib import Path

import pytest

from lemonaid.brief import command
from lemonaid.threads import cli, reading

_BRIEF = """\
# Ship it

Brief-ID: MotorHoe.ship-it

## Now

### Needs Ada

- approve the plan

## Goal
"""


@pytest.fixture
def brief(tmp_path, monkeypatch) -> Path:
    path = tmp_path / "ship.md"
    path.write_text(_BRIEF)
    monkeypatch.setattr(command, "own_brief", lambda args: (path, ""))
    return path


def _run(*argv: str) -> None:
    parser = argparse.ArgumentParser()
    cli.add_parsers(parser.add_subparsers())
    args = parser.parse_args(argv)
    args.func(args)


def test_a_thread_the_lemon_starts_is_pointed_to_from_needs(brief):
    _run("ask", "--self", "Merge #12 now?\n\n- CI is **green**")

    text = brief.read_text()
    [entry] = reading.entries(text)
    assert (entry.turns[0].who, entry.asks) == ("MotorHoe", True)
    assert "### Needs Ada\n\n- approve the plan\n- T1: Merge #12 now?\n" in text


def test_settling_takes_the_thread_out_of_needs_and_keeps_it(brief):
    _run("ask", "--self", "Merge #12 now?")
    _run("reply", "--self", "T1", "Never mind.")
    _run("settle", "--self", "1", "CI answered it")

    text = brief.read_text()
    [entry] = reading.entries(text)
    assert [turn.text for turn in entry.turns] == ["Merge #12 now?", "Never mind."]
    assert entry.settled and entry.settled.reason == "CI answered it"
    assert "T1:" not in text.split("## Goal")[0].split("## Threads")[0]
    assert "- approve the plan" in text


def test_settling_a_thread_with_no_needs_bullet_leaves_needs_alone(brief):
    _run("ask", "--self", "Merge?")
    brief.write_text(brief.read_text().replace("- T1: Merge?\n", ""))
    _run("settle", "--self", "1")

    assert "### Needs Ada\n\n- approve the plan\n" in brief.read_text()


def test_there_is_no_settling_a_thread_that_is_not_there(brief):
    with pytest.raises(SystemExit):
        _run("settle", "--self", "4")

    assert brief.read_text() == _BRIEF


_BUDGET = _BRIEF.replace(
    "- approve the plan\n\n",
    "- T1: Pick a budget\n\n## Questions\n\n### T1\n\n- **Context:** two quotes.\n\n",
)


def test_a_thread_never_takes_the_label_of_a_question(brief):
    brief.write_text(_BUDGET)
    _run("ask", "--self", "Merge?")

    assert [entry.number for entry in reading.entries(brief.read_text())] == [2]


def test_settling_leaves_a_question_that_shares_the_threads_label(brief):
    thread = "## Threads\n\n### T1: Note\n\n#### Ada (2026-12-24 14:50)\n\nNote\n\n## Goal"
    brief.write_text(_BUDGET.replace("## Goal", thread))
    _run("settle", "--self", "1")

    text = brief.read_text()
    assert reading.entries(text)[0].settled
    assert "- T1: Pick a budget" in text
    assert "- **Context:** two quotes." in text
