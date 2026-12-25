"""Claude's picker, as Claude Code 2.1.358 draws it."""

import json

import pytest

from lemonaid.config import Config
from lemonaid.harness.claude import model_switch
from lemonaid.harness.models import Model
from lemonaid.messages import autoresume_tmux

from . import shared

_SHOWN = ["Opus 5.6", "Sonnet 5.6 \u2714"]
_OLDER = ["Opus 5.5", "Haiku 4.5"]


def _lines(terminal: shared.Terminal) -> list[str]:
    fold = "\u25be   More models" if terminal.unfolded else "\u25b8   More models"
    numbered = [f"{i}.  {label}" for i, label in enumerate(_SHOWN, 1)]
    older = [f"{i}.  {label}" for i, label in enumerate(_OLDER, len(_SHOWN) + 1)]
    return [*numbered, fold, *(older if terminal.unfolded else [])]


def _draw(terminal: shared.Terminal) -> str:
    """Mid-turn, Claude leaves its empty composer on screen under the picker."""
    if terminal.showing == "confirm":
        picker = [
            "  Switch model?",
            "  \u276f 1. Yes, switch",
            "    2. No, go back",
            "  enter to confirm \u00b7 esc to cancel",
        ]
    elif terminal.showing == "model":
        picker = [
            "  Select model",
            "  Your pick is the default for new sessions.",
            *(
                f"  {shared.CLAUDE if i == terminal.at else ' '} {line}           What it is for"
                for i, line in enumerate(_lines(terminal))
            ),
            "  s to use this session only \u00b7 enter to save \u00b7 esc to cancel",
        ]
    else:
        picker = []
    return "\n".join(
        ["\u276f 1. an earlier prompt", *picker, shared.COMPOSER, f"      {terminal.notice}"]
    )


@pytest.fixture
def lemon(tmp_path):
    transcript = tmp_path / "talk.jsonl"
    transcript.write_text("")
    return shared.row("claude:one", transcript_path=str(transcript)), transcript


def _terminal(transcript, confirms: bool, records: str) -> shared.Terminal:
    def took(terminal: shared.Terminal) -> None:
        terminal.showing = ""
        if records:
            said = f"<local-command-stdout>{records}</local-command-stdout>"
            transcript.write_text(json.dumps({"message": {"content": said}}) + "\n")

    def on_key(terminal: shared.Terminal, key: str) -> None:
        lines = _lines(terminal)
        match terminal.showing, key:
            case "model", "Down":
                terminal.at = (terminal.at + 1) % len(lines)
            case "model", "Enter":
                assert "More models" in lines[terminal.at], "Enter would save a new default"
                terminal.unfolded = not terminal.unfolded
            case "model", "s" if confirms:
                terminal.showing = "confirm"
            case ("model", "s") | ("confirm", "Enter"):
                took(terminal)
            case _, "Escape":
                terminal.showing = ""

    return shared.Terminal(_draw, on_key, at=1)


def _switch(row, terminal: shared.Terminal, label: str) -> str:
    return model_switch.switch(row, Model("x", label, ""), terminal.front_end(), Config())


def test_a_switch_is_for_this_session_and_confirms_losing_the_cache(lemon):
    row, transcript = lemon
    terminal = _terminal(transcript, True, "Set model to `Opus 5.6` for this session only")

    assert _switch(row, terminal, "Opus 5.6") == ""
    assert terminal.keys[-2:] == ["s", "Enter"]


def test_an_older_model_is_found_under_more_models(lemon):
    row, transcript = lemon
    terminal = _terminal(transcript, False, "Set model to `Haiku 4.5` for this session only")

    assert _switch(row, terminal, "Haiku 4.5") == ""
    assert terminal.keys == ["Down", "Enter", "Down", "Down", "s"]


def test_a_switch_mid_turn_counts_by_the_notice_under_the_composer(lemon):
    row, transcript = lemon  # Claude records it only when the turn ends
    terminal = _terminal(transcript, False, "")
    terminal.notice = "Set model to Opus 5.6 (default) for this session only"

    assert _switch(row, terminal, "Opus 5.6") == ""


@pytest.mark.parametrize("notice", ["", "Set model to Sonnet 5.6 for this session only"])
def test_a_closed_picker_alone_does_not_count(lemon, notice):
    row, transcript = lemon
    terminal = _terminal(transcript, False, "")
    terminal.notice = notice

    assert "couldn't confirm" in _switch(row, terminal, "Opus 5.6")
    assert "Escape" not in terminal.keys


@pytest.mark.parametrize(
    "recorded", ["Set model to `Opus 5.65` for this session only", "Kept model as `Sonnet 5.6`"]
)
def test_a_record_of_another_model_is_not_the_switch(lemon, recorded):
    row, transcript = lemon

    assert _switch(row, _terminal(transcript, False, recorded), "Opus 5.6") == (
        f"Claude didn't switch: {recorded}"
    )


def test_picking_the_model_it_already_runs_counts(lemon):
    row, transcript = lemon

    assert _switch(row, _terminal(transcript, False, "Kept model as `Opus 5.6`"), "Opus 5.6") == ""


def test_default_is_recorded_as_the_model_it_stands_for():
    default = Model("default", "Default (recommended)", "Opus 5.6 \u00b7 For complex work")

    assert model_switch._took("Set model to `Opus 5.6 (default)` for this session only", default)
    assert not model_switch._took("Set model to `Sonnet 5.6` for this session only", default)


def test_nothing_is_typed_while_a_picker_shows_over_an_empty_composer(lemon):
    _, transcript = lemon
    terminal = _terminal(transcript, False, "")
    for showing in ("model", "confirm"):
        terminal.showing = showing

        assert not autoresume_tmux.ready_for_input(_draw(terminal))

    terminal.showing = ""
    assert autoresume_tmux.ready_for_input(_draw(terminal))


def test_a_refusal_claude_records_is_reported(lemon):
    row, transcript = lemon
    terminal = _terminal(transcript, False, "Your organization doesn't allow that model")

    assert _switch(row, terminal, "Opus 5.6") == (
        "Claude didn't switch: Your organization doesn't allow that model"
    )


def test_a_model_the_picker_lacks_leaves_the_picker_closed(lemon):
    row, transcript = lemon
    terminal = _terminal(transcript, False, "")

    assert _switch(row, terminal, "Fable 9") == "its /model picker doesn't offer Fable 9"
    assert terminal.showing == ""
    assert "s" not in terminal.keys
