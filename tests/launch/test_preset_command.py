"""A preset whose `command` is a program lemonaid can't recognize as the harness it starts."""

import shlex
from pathlib import Path

import pytest

from lemonaid import launch_config
from lemonaid.config import TmuxSessionConfig
from lemonaid.launch import codex_hosted, command, harness_launches, resolve
from lemonaid.launch.model_choice import Choice


def _resolved(starts, args=(), program="/opt/my agent", **kwargs):
    preset = launch_config.Preset(starts, args, command=program)
    config = TmuxSessionConfig(
        templates={"old": ["claude --model old"]},
        launch=launch_config.Settings(presets={"mine": preset}),
    )
    return resolve.resolve(config, **{"preset": "mine", **kwargs})


def _words(resolved, *args, **kwargs):
    line, _ = command.harness_line(resolved.line, *args, harness=resolved.harness, **kwargs)
    return shlex.split(line)


def test_it_starts_with_what_claude_takes(tmp_path):
    resolved = _resolved("claude", ("--remote-control",))

    assert _words(resolved, tmp_path, "go", title="Task", docs_flags=["--docs", "x"]) == [
        *("env", "-u", "LEMONAID_PROMPT", "/opt/my agent"),
        *("--name", "Task", "--docs", "x", "--remote-control", "--", "$LEMONAID_PROMPT"),
    ]


def test_it_starts_with_what_codex_takes(tmp_path):
    words = _words(_resolved("codex", ("--no-daemon",)), tmp_path, writable=[Path("/w")])

    assert words[0] == "/opt/my agent"
    assert 'sandbox_workspace_write.writable_roots=["/w"]' in words
    assert any(word.startswith("projects=") for word in words)


def test_a_codex_one_is_checked_as_codex():
    def why(args):
        resolved = _resolved("codex", args)
        return harness_launches.unclaimable(resolved.line, resolved.harness)

    assert "shared app-server" in why(())
    assert why(("--no-daemon",)) == ""


def test_a_codex_one_on_the_daemon_resumes_its_thread_with_its_own_program(tmp_path, monkeypatch):
    asked = {}

    def create_thread(address, params, name):
        asked.update(params)
        return "t1", {}

    monkeypatch.setattr(codex_hosted.daemon, "create_thread", create_thread)
    resolved = _resolved("codex", ("--remote", "unix://"), choice=Choice("small", "low"))
    server = harness_launches.server(resolved.line, resolved.harness)
    line = harness_launches.bind(
        server, resolved.line, [], tmp_path, "Task", "", True, resolved.harness
    )

    assert shlex.split(line)[0] == "/opt/my agent"
    assert shlex.split(line)[-2:] == ["resume", "t1"]
    assert asked["model"] == "small"
    assert asked["config"]["model_reasoning_effort"] == "low"


def test_a_chosen_model_replaces_the_preset_s():
    resolved = _resolved("claude", ("--model", "old", "-v"), choice=Choice("new"))
    assert shlex.split(resolved.line) == ["/opt/my agent", "--model", "new", "-v"]


def test_a_bare_harness_takes_a_model():
    resolved = _resolved("claude", preset="", harness="codex", choice=Choice("new"))
    assert resolved.line == "codex --model new"


@pytest.mark.parametrize(
    ("kwargs", "why"),
    [
        ({"preset": "", "harness": "other-cli"}, "doesn't know which harness"),
        ({"preset": "", "harness": "old"}, "tmux-session template"),
    ],
)
def test_a_model_is_refused_where_it_can_t_be_set(kwargs, why):
    with pytest.raises(ValueError, match=why):
        _resolved("claude", choice=Choice("new"), **kwargs)


def test_a_model_is_refused_for_a_script_that_depends_on_the_directory(tmp_path, monkeypatch):
    agent = tmp_path / "agent"
    agent.write_text('#!/bin/sh\nexec claude "$@"\n')
    agent.chmod(0o755)
    monkeypatch.chdir(tmp_path)
    config = TmuxSessionConfig(
        launch=launch_config.Settings(presets={"mine": launch_config.Preset("./agent")})
    )

    with pytest.raises(ValueError, match="doesn't know which harness"):
        resolve.resolve(config, preset="mine", choice=Choice("new"))


def test_a_command_needs_a_known_harness():
    with pytest.raises(ValueError, match="claude or codex, not 'claude-2'"):
        _resolved("claude-2")


def test_the_config_s_command_is_read_with_its_home_expanded(monkeypatch):
    monkeypatch.setenv("HOME", "/h")
    parsed = launch_config.parse(
        {"presets": {"mine": {"harness": "claude", "command": "~/bin/agent"}}}
    )
    assert parsed.presets["mine"].program == "/h/bin/agent"


@pytest.mark.parametrize("value", ["", " ", 3])
def test_an_unusable_command_fails_with_the_config_location(value):
    with pytest.raises(ValueError, match=r"launch\.presets\.bad\] command"):
        launch_config.parse({"presets": {"bad": {"harness": "claude", "command": value}}})
