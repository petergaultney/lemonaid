"""tmux 3.8 reports no `pane_pid` for a dead pane; 3.6 keeps the pid the pane had."""

import dataclasses

import pytest

from lemonaid.launch.restart import pane

_LIVE = pane.Pane("/socket", "%4", "@2", "/dev/ttys004", 321, False, "/work")


def _dead(pid: int, tty: str = _LIVE.tty) -> pane.Pane:
    return dataclasses.replace(_LIVE, pid=pid, dead=True, tty=tty)


def test_a_dead_pane_is_read_without_a_pid():
    fields = ["%4", "@2", "/dev/ttys004", "", "1", "/work"]

    assert pane.parsed("/socket", fields) == _dead(0)


def test_a_reported_pid_is_read_as_it_is():
    fields = ["%4", "@2", "/dev/ttys004", "321", "0", "/work"]

    assert pane.parsed("/socket", fields) == _LIVE


@pytest.mark.parametrize("pid", [0, 321])
def test_a_dead_pane_is_still_the_reserved_pane(pid):
    assert pane.same(_LIVE, _dead(pid))


def test_a_pane_respawned_since_it_was_found_dead_has_changed():
    assert not pane.same(_dead(0), dataclasses.replace(_LIVE, pid=654))


def test_a_pane_that_died_again_on_another_terminal_has_changed():
    assert not pane.same(_LIVE, _dead(0, tty="/dev/ttys009"))


def test_a_dead_pane_that_reports_another_pid_has_changed():
    assert not pane.same(_LIVE, _dead(654))
