"""Codex's two routes: its shared daemon, and the picker codex-cli 0.180 draws."""

import json

from lemonaid.config import Config
from lemonaid.harness.codex import daemon, location, model_switch
from lemonaid.harness.models import Model
from lemonaid.launch import codex_hosted_stop

from . import shared

_LUNA = Model("gpt-6-luna", "GPT-6-Luna", "", effort="medium")


def test_a_lemon_on_the_daemon_is_switched_there(monkeypatch):
    row = shared.row("codex:t1", **{location.DAEMON_KEY: True})
    monkeypatch.setattr(codex_hosted_stop, "find", lambda rows: {"t1": "unix:///d.sock"})
    asked = []
    monkeypatch.setattr(daemon, "set_model", lambda *args: asked.append(args))

    assert model_switch.switch(row, _LUNA, None, Config()) == ""
    assert asked == [("unix:///d.sock", "t1", "gpt-6-luna", "medium")]


def test_a_daemon_that_does_not_answer_says_so(monkeypatch):
    row = shared.row("codex:t1", **{location.DAEMON_KEY: True})
    monkeypatch.setattr(codex_hosted_stop, "find", lambda rows: {"t1": "unix:///d.sock"})

    def refuse(*args):
        raise daemon.Unreachable("thread not found")

    monkeypatch.setattr(daemon, "set_model", refuse)

    assert model_switch.switch(row, _LUNA, None, Config()) == "thread not found"


def _draw(terminal: shared.Terminal) -> str:
    match terminal.showing:
        case "model":  # Codex numbers only its first nine lines
            rows = ["1. GPT-6 Sol (current)  Everyday work.", "   GPT-6 Luna   Fast."]
            title, leave = "  Select Model and Effort", "  enter select \u00b7 esc back"
        case "effort":
            rows = ["1. Low   Fast responses", "2. Medium (default)  Balanced"]
            title = "  Select Reasoning Level for GPT-6 Luna"
            leave = "  enter default \u00b7 s session \u00b7 esc back"
        case _:
            return "\u203a Ask Codex to do anything"
    marked = [f"{shared.CODEX if i == terminal.at else ' '} {line}" for i, line in enumerate(rows)]
    return "\n".join([title, *marked, leave])


def test_a_lemon_with_its_own_server_is_switched_in_its_picker_for_the_session(tmp_path):
    rollout = tmp_path / "rollout.jsonl"
    rollout.write_text("")
    row = shared.row("codex:t2", session_path=str(rollout), **{location.DAEMON_KEY: False})

    def on_key(terminal: shared.Terminal, key: str) -> None:
        match terminal.showing, key:
            case "model", "Down":
                terminal.at = (terminal.at + 1) % 2
            case "model", "Enter":
                terminal.showing = "effort"
            case "effort", "s":
                terminal.showing = ""
                settings = {"thread_settings": {"model": "gpt-6-luna"}}
                payload = {"type": "thread_settings_applied", **settings}
                rollout.write_text(json.dumps({"payload": payload}) + "\n")

    terminal = shared.Terminal(_draw, on_key)

    assert model_switch.switch(row, _LUNA, terminal.front_end(), Config()) == ""
    assert terminal.keys == ["Down", "Enter", "s"]


def test_a_terminal_lemonaid_cannot_press_keys_in_says_to_switch_there():
    row = shared.row("codex:t3", **{location.DAEMON_KEY: False})

    assert "type /model there" in model_switch.switch(row, _LUNA, None, Config())
