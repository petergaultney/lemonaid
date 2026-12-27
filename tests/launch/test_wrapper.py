"""A script that becomes Claude is launched as Claude is."""

import shlex
from pathlib import Path

import pytest

from lemonaid.launch import command, harness_launches


def _script(folder: Path, name: str, text: str) -> Path:
    folder.mkdir(exist_ok=True)
    path = folder / name
    path.write_text(text)
    path.chmod(0o755)
    return path


@pytest.mark.parametrize(
    "text",
    [
        '#!/bin/sh\n# Set up, then become claude.\nsetup && exec claude "$@"\n',
        '#!/bin/sh\nsetup "$HOME/a; b" && exec claude "$@"\n',
        '#!/usr/bin/env bash\nset -e\nsetup\nexec /opt/bin/claude "$@"\n\n# done\n',
    ],
)
def test_a_script_that_becomes_claude_is_claude(tmp_path, text):
    assert (
        harness_launches.starting(
            f"{_script(tmp_path, 'my-agent', text)} --model opus", tmp_path
        ).name
        == "claude"
    )


@pytest.mark.parametrize(
    "text",
    [
        '#!/bin/sh\nexec claude --settings mine.json "$@"\n',
        "#!/bin/sh\nexec claude\n",
        '#!/bin/sh\nexec claude-monitor "$@"\n',
        '#!/bin/sh\nexec claude "$@" | tee log\n',
        '#!/bin/sh\nexec other "$@" # old: setup && exec claude "$@"\n',
        '#!/bin/sh\nother "$@" # old: setup && exec claude "$@"\n',
        '#!/bin/sh\necho \'then; exec claude "$@"\n',
        '#!/bin/sh\necho then \\\nexec claude "$@"\n',
        '#!/bin/sh\n[ -n "$OTHER" ] && exec other "$@"\nexec claude "$@"\n',
        '#!/bin/sh\n# exec claude "$@"\nexec other "$@"\n',
        '#!/usr/bin/env python3\nexec claude "$@"\n',
        "",
    ],
)
def test_any_other_script_is_not(tmp_path, text):
    assert (
        harness_launches.starting(str(_script(tmp_path, "claude-like", text)), tmp_path).name == ""
    )


def test_a_program_that_is_not_found_is_not_claude(tmp_path):
    assert harness_launches.starting("no-such-program-here --model opus", tmp_path).name == ""


def test_a_relative_program_is_the_one_in_the_launch_directory(tmp_path, monkeypatch):
    becomes, other = '#!/bin/sh\nexec claude "$@"\n', '#!/bin/sh\nexec other "$@"\n'
    _script(tmp_path / "bin", "my-agent", becomes)
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))
    _script(tmp_path / "wraps", "my-agent", becomes)
    _script(tmp_path / "differs", "my-agent", other)

    assert harness_launches.starting("./my-agent", tmp_path / "wraps").name == "claude"
    assert harness_launches.starting("./my-agent", tmp_path / "differs").name == ""


def test_a_wrapper_on_the_path_gets_what_claude_gets(tmp_path, monkeypatch):
    _script(tmp_path / "bin", "my-agent", '#!/bin/sh\nsetup && exec claude "$@"\n')
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))

    line, _ = command.harness_line(
        "my-agent --model opus",
        tmp_path,
        "go",
        title="Fix the cache",
        docs_flags=["--append-system-prompt-file", "/s/a.md"],
    )

    assert shlex.split(line) == [
        *("env", "-u", "LEMONAID_PROMPT", "my-agent", "--name", "Fix the cache"),
        *("--append-system-prompt-file", "/s/a.md", "--model", "opus", "--", "$LEMONAID_PROMPT"),
    ]
