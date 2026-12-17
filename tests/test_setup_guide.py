"""docs/setup.md gives lines to paste into people's files, so each has to work as written."""

import argparse
import dataclasses
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from lemonaid import config, for_lemons
from lemonaid.launch import resolve

_DOCS = Path(__file__).parent.parent / "docs"
_GUIDE = (_DOCS / "setup.md").read_text()


def _blocks(language: str) -> list[str]:
    return re.findall(rf"^```{language}\n(.*?)^```$", _GUIDE, re.M | re.S)


def _print_setup(capsys) -> str:
    parser = argparse.ArgumentParser()
    for_lemons.setup_parser(parser.add_subparsers())
    args = parser.parse_args(["for-lemons", "setup"])
    args.func(args)
    return capsys.readouterr().out


def test_the_setup_topic_prints_the_page_people_read(capsys):
    assert _print_setup(capsys) == _GUIDE


@pytest.mark.parametrize("block", _blocks("toml"))
def test_each_config_block_changes_the_config_without_a_warning(block, tmp_path, capsys):
    path = tmp_path / "config.toml"
    path.write_text(block)
    loaded = config.load_config(path)

    assert capsys.readouterr().err == ""
    assert dataclasses.asdict(loaded) != dataclasses.asdict(config.Config())


@pytest.mark.parametrize("block", _blocks("toml"))
def test_each_config_key_is_in_the_reference(block):
    reference = (_DOCS / "config.md").read_text()

    for key in re.findall(r"^([a-z_]+) = ", block, re.M):
        assert re.search(rf"`{key}`|^{key} = ", reference, re.M), key


def test_the_claude_settings_are_valid_json():
    blocks = _blocks("json")

    assert blocks
    for block in blocks:
        json.loads(block)


def test_the_status_line_matches_the_tmux_docs():
    """The two pages give the same setup, so a change to one has to reach the other."""
    documented = (_DOCS / "tmux.md").read_text().splitlines()

    for line in "".join(_blocks("tmux")).splitlines():
        assert line in documented


def _launched(text: str, path: Path) -> str:
    path.write_text(text)
    return resolve.resolve(config.load_config(path).tmux_session).line


def _launch_blocks() -> tuple[str, str]:
    preset, default = (block for block in _blocks("toml") if "[launch" in block)
    return preset, default


@pytest.mark.parametrize(
    "theirs, starts",
    [
        ('[tmux-session.templates]\ndefault = ["claude --model opus"]\n', "claude --model opus"),
        ('[launch]\nshape = "pair"\n[tmux-session.shapes.pair]\nwindows = ["{lemon}", ""]\n', ""),
    ],
)
def test_adding_a_preset_keeps_what_a_plain_launch_already_starts(theirs, starts, tmp_path):
    preset, _ = _launch_blocks()
    path = tmp_path / "config.toml"

    assert _launched(theirs, path) == starts
    assert _launched(theirs + preset, path) == starts


def test_the_first_preset_with_its_default_still_starts_claude(tmp_path):
    assert _launched("".join(_launch_blocks()), tmp_path / "config.toml") == "claude"


@pytest.mark.parametrize(
    "text, warns",
    [
        ("[tui]\nbrief_status = true\n", False),
        ("[tui]\nbrief_status = true\n[tui]\nmid_turn_working = true\n", True),
    ],
)
def test_config_show_warns_on_stderr_about_a_bad_edit(text, warns, tmp_path, monkeypatch):
    path = tmp_path / "config.toml"
    path.write_text(text)
    monkeypatch.setenv("LEMONAID_CONFIG", str(path))
    shown = subprocess.run(
        [sys.executable, "-m", "lemonaid", "config", "show"], capture_output=True, text=True
    )

    assert ("Warning:" in shown.stderr) is warns
    assert bool(shown.stderr) is warns
