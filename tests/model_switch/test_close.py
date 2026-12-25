"""Escape stops a turn when no picker takes it, so closing sends one only to a picker it sees."""

import pytest

from lemonaid.harness import model_picker

from . import shared

_TITLES = ("Switch model?", "Select model")
_ROW = f"  {shared.CLAUDE} 1. Opus 5.6"
_INNER = f"  Switch model?\n{_ROW}\n  esc to cancel"
_OUTER = f"  Select model\n{_ROW}\n  esc to cancel"


def _closed(*screens: str) -> list[str]:
    """The keys pressed while the terminal shows *screens* in turn, the last from then on."""
    left, pressed = list(screens), []

    def press(key: str) -> str:
        pressed.append(key)
        return ""

    model_picker.close(
        model_picker.Keys(lambda: left.pop(0) if len(left) > 1 else left[0], press), _TITLES
    )
    return pressed


def test_each_picker_seen_gets_one_escape():
    assert _closed(_INNER, _INNER, _OUTER, _OUTER, shared.COMPOSER) == ["Escape", "Escape"]


def test_a_picker_slow_to_close_gets_no_second_escape():
    assert _closed(_INNER) == ["Escape"]


def test_a_dialog_that_closes_to_the_composer_gets_no_second_escape():
    assert _closed(_INNER, shared.COMPOSER) == ["Escape"]


def test_conversation_text_is_not_a_picker():
    words = "Select model for next turn\nSome ordinary text\nesc to cancel"
    quoted = f"{_OUTER}\nThat is what it draws.\nIt has a footer.\n{shared.COMPOSER}"

    for screen in ("", words, f"{words}\n{shared.COMPOSER}", quoted):
        assert _closed(screen) == []


@pytest.mark.parametrize("title", ["A title as wide as the terminal", "Select model for this one"])
def test_a_picker_over_a_composer_with_a_long_title_is_seen(title):
    titled = f" {title}\u2026 \u2500\n\u276f \n" + "\u2500" * 40
    over = f"{_OUTER}\n{titled}"

    assert _closed(over, over, titled) == ["Escape"]
