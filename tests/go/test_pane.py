"""`go --pane` asks the caller's own front end to bring a pane forward."""

import dataclasses

import pytest

from lemonaid.front_end import pick

from .shared import run


@dataclasses.dataclass
class _Focused:
    """The (instance, pane) the caller's front end was asked to bring forward, and its answer."""

    calls: list = dataclasses.field(default_factory=list)
    refusal: str = ""


@pytest.fixture
def focused(monkeypatch):
    focused = _Focused()

    def focus(instance, pane):
        focused.calls.append((instance, pane))
        return focused.refusal

    tmux = dataclasses.replace(pick.named("tmux"), focus=focus)
    monkeypatch.setattr(pick, "around_caller", lambda: tmux)
    return focused


def test_the_pane_comes_forward_on_the_named_instance(focused):
    run("--pane", "%5", "--instance", "/tmp/tmux.sock")

    assert focused.calls == [("/tmp/tmux.sock", "%5")]


def test_a_refusal_fails_with_the_front_ends_reason(focused, capsys):
    focused.refusal = "you aren't in a pane of that tmux server"

    with pytest.raises(SystemExit):
        run("--pane", "%5", "--instance", "/elsewhere")

    assert capsys.readouterr().err == (
        "lemonaid go: not brought forward: you aren't in a pane of that tmux server\n"
    )


def test_a_pane_and_a_lemon_together_are_refused(focused, capsys):
    with pytest.raises(SystemExit):
        run("codex:jump", "--pane", "%5")

    assert "--pane takes no lemon" in capsys.readouterr().err
    assert focused.calls == []


def test_outside_every_front_end_there_is_nowhere_to_bring_it(monkeypatch, capsys):
    monkeypatch.setattr(pick, "around_caller", lambda: None)

    with pytest.raises(SystemExit):
        run("--pane", "%5", "--instance", "/s")

    assert "--pane needs a tmux or WezTerm pane to run in" in capsys.readouterr().err
