"""Switching a lemon's model from its page, to one its harness lists."""

import pytest

from lemonaid import slash
from lemonaid.config import Config
from lemonaid.harness import switchers
from lemonaid.harness.models import Model, Switcher
from lemonaid.inbox import db
from lemonaid.slash.entry import Command
from lemonaid.stand import commands, lemon, models

CHANNEL = "codex:one"
_SOL = Model("gpt-6-sol", "GPT-6-Sol", "", effort="medium")
_LUNA = Model("gpt-6-luna", "GPT-6-Luna", "", effort="low")


@pytest.fixture
def listed(monkeypatch, tmp_path):
    """The models each asking of Codex lists, in order; the last repeats."""
    answers = [(_SOL,)]
    monkeypatch.setattr(commands, "_kept", {})

    def read(cwd, timeout):
        found = answers.pop(0) if len(answers) > 1 else answers[0]
        return [Command("/model", "<model>", "", choices=found)]

    monkeypatch.setattr(slash.codex, "read", read)
    with db.connect() as conn:
        db.register_working(
            conn, CHANNEL, "", name="x", metadata={"cwd": str(tmp_path)}, switch_source="tmux"
        )
    return answers


@pytest.fixture
def switched(monkeypatch):
    seen = []

    def switch(row, model, end, config):
        seen.append(model)
        return ""

    monkeypatch.setattr(switchers, "of", lambda channel: Switcher("Codex", switch))
    return seen


@pytest.mark.parametrize("name", ["gpt-6-sol", "GPT-6 Sol", " GPT-6-SOL "])
def test_a_model_is_named_as_codex_takes_or_shows_it(listed, switched, name):
    assert models.switch(CHANNEL, name, Config()) == {
        "problem": "",
        "said": "GPT-6-Sol at medium effort from its next turn",
    }
    assert switched == [_SOL]


def test_a_name_codex_does_not_list_is_refused_with_the_ones_it_does(listed, switched):
    assert models.switch(CHANNEL, "gpt-sol-6", Config())["problem"] == (
        "no model named gpt-sol-6; Codex takes gpt-6-sol"
    )
    assert models.switch(CHANNEL, "", Config())["problem"] == "which model? Codex takes gpt-6-sol"
    assert switched == []


def test_an_alias_is_listed_with_and_named_by_the_model_it_stands_for(listed, switched):
    default = Model("default", "Default (recommended)", "", "claude-opus-5-6")
    opus = Model("opus", "Opus 5.6", "", "claude-opus-5-6")
    listed[:] = [(default, opus)]

    assert models.switch(CHANNEL, "", Config())["problem"] == (
        "which model? Codex takes default (claude-opus-5-6), opus (claude-opus-5-6)"
    )
    models.switch(CHANNEL, "claude-opus-5-6", Config())
    assert switched == [opus]


def test_a_model_newer_than_the_kept_list_is_asked_for_again(listed, switched):
    listed.append((_SOL, _LUNA))
    commands.of(CHANNEL)

    assert models.switch(CHANNEL, "gpt-6-luna", Config())["problem"] == ""
    assert switched == [_LUNA]


def test_a_lemon_whose_harness_has_no_switcher_says_so(listed):
    with db.connect() as conn:
        db.register_working(conn, "opencode:one", "", name="x", switch_source="tmux")

    assert models.switch("opencode:one", "x", Config())["problem"] == (
        "lemonaid can't switch this lemon's model"
    )
    assert models.switch("codex:gone", "x", Config())["problem"] == "No live lemon on codex:gone"


def test_a_message_sent_during_a_switch_is_held_back(listed, monkeypatch):
    held = []

    def switch(row, model, end, config):
        held.append(lemon.say(CHANNEL, "hello", Config()))
        return ""

    monkeypatch.setattr(switchers, "of", lambda channel: Switcher("Codex", switch))
    models.switch(CHANNEL, "gpt-6-sol", Config())

    assert held == ["its model is being switched; send this again in a moment"]
    assert not models.switching(CHANNEL)
