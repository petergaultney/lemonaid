import stat
import sys

from lemonaid.plugins import command


def _script(folder, name):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_text("#!/bin/sh\n")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return str(path)


def test_a_script_missing_from_path_is_found_in_the_tool_bin(tmp_path, monkeypatch):
    elsewhere = tmp_path / "venv" / "bin"
    elsewhere.mkdir(parents=True)
    monkeypatch.setattr(sys, "executable", str(elsewhere / "python"))
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    monkeypatch.setenv("XDG_BIN_HOME", str(tmp_path / "tools"))
    tool = _script(tmp_path / "tools", "lemonaid-slack")

    assert command.argv("lemonaid-slack --flag") == (tool, "--flag")


def test_a_script_beside_the_interpreter_wins_over_the_tool_bin(tmp_path, monkeypatch):
    venv = tmp_path / "venv" / "bin"
    monkeypatch.setattr(sys, "executable", str(venv / "python"))
    monkeypatch.setenv("PATH", "")
    monkeypatch.setenv("XDG_BIN_HOME", str(tmp_path / "tools"))
    _script(tmp_path / "tools", "lemonaid-slack")
    beside = _script(venv, "lemonaid-slack")

    assert command.argv("lemonaid-slack") == (beside,)


def test_an_unfound_program_is_left_for_the_caller_to_report(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", "")
    monkeypatch.setenv("XDG_BIN_HOME", str(tmp_path))

    assert command.argv("no-such-thing x") == ("no-such-thing", "x")
