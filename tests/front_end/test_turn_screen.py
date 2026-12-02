"""A harness's screen shows a turn one Escape interrupts only by its own hint near the composer."""

from lemonaid.front_end import turn_screen

_CLAUDE_BUSY = (
    "⏺ Bash(sleep 25)\n"
    "✻ Churning... (12s)\n"
    "\x1b[38;5;244m──────\x1b[39m\n"
    "\u276f \n"
    "\x1b[38;5;244m──────\x1b[39m\n"
    "  \x1b[38;5;220m⏵⏵ auto mode on (shift+tab to cycle)\x1b[39m"
    " \x1b[38;5;246m· esc to interrupt\x1b[39m\n"
)
_CLAUDE_IDLE = _CLAUDE_BUSY.replace(" \x1b[38;5;246m· esc to interrupt\x1b[39m", "")
_CODEX_BUSY = (
    "• I'll run sleep 60, then reply DONE.\n"
    "\n"
    "• Working (6s • esc to interrupt) · 1 background terminal running\n"
    "\n"
    "\n"
    "\u203a Ask Codex to do anything\n"
    "\n"
    "  ~/work · Context 4% used\n"
    "  ← for agents · ? for shortcuts\n"
)
_CODEX_IDLE = (
    "■ Conversation interrupted - use /feedback if something went wrong\n"
    "\n"
    "\u203a Ask Codex to do anything\n"
    "\n"
    "  ~/work · Context 4% used\n"
)


def test_a_running_turn_shows_by_each_harness_hint():
    assert turn_screen.interruptible(_CLAUDE_BUSY)
    assert turn_screen.interruptible(_CODEX_BUSY)


def test_an_idle_composer_shows_no_turn():
    assert not turn_screen.interruptible(_CLAUDE_IDLE)
    assert not turn_screen.interruptible(_CODEX_IDLE)


def test_the_hint_quoted_just_above_the_composer_is_not_a_turn():
    assert not turn_screen.interruptible("The shortcut is \u00b7 esc to interrupt\n" + _CLAUDE_IDLE)
    assert not turn_screen.interruptible(
        "\u2022 The status line says esc to interrupt\n\n" + _CODEX_IDLE
    )


def test_the_hint_typed_in_a_draft_is_not_a_turn():
    drafted = _CLAUDE_IDLE.replace("\u276f \n", "\u276f first line\n  \u00b7 esc to interrupt\n")
    assert not turn_screen.interruptible(drafted)


def test_a_screen_with_no_composer_shows_no_turn():
    assert not turn_screen.interruptible("• Working (6s • esc to interrupt)\n")
