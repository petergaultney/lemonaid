"""Whether opening a tmux session also moves the user's terminal there."""

import argparse

import pytest

from lemonaid.front_end import take_terminal

_HARNESS_ENV = (
    "LEMONAID_CHANNEL",
    "CLAUDE_CODE_SESSION_ID",
    "CODEX_THREAD_ID",
    "OPENCLAW_SESSION_KEY",
    "OPENCODE",
)


@pytest.fixture(autouse=True)
def _no_harness(monkeypatch):
    for name in _HARNESS_ENV:
        monkeypatch.delenv(name, raising=False)


def _wanted(*argv: str) -> bool:
    parser = argparse.ArgumentParser()
    take_terminal.add_arguments(parser)
    return take_terminal.wanted(parser.parse_args(argv))


def test_a_persons_command_switches_unless_detached():
    assert _wanted()
    assert not _wanted("--detach")


@pytest.mark.parametrize("variable", _HARNESS_ENV)
def test_a_lemons_command_switches_only_when_asked(monkeypatch, capsys, variable):
    monkeypatch.setenv(variable, "x")

    assert not _wanted()
    assert "--switch" in capsys.readouterr().err
    assert _wanted("--switch")
    assert not _wanted("-d")
    assert capsys.readouterr().err == ""
