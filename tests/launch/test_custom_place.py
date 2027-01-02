import argparse
import json
import time

import pytest

from lemonaid import launch_config
from lemonaid.brief import store
from lemonaid.brief.handoff import launch as handoff_launch
from lemonaid.config import Config, PlaceRoot, PlacesConfig, TmuxSessionConfig
from lemonaid.front_end.tmux import session
from lemonaid.inbox import db
from lemonaid.launch import passthrough
from lemonaid.places import cli
from tests.test_places_open_launch import _recorder, _wait_for, tmux  # noqa: F401


@pytest.mark.parametrize("use_separator", [False, True])
def test_place_runs_shape_and_custom_lemon_and_attaches_at_shape_slot(
    monkeypatch,
    capsys,
    tmp_path,
    use_separator,
    tmux,  # noqa: F811
):
    executable, out = _recorder(tmp_path)
    editor_marker = tmp_path / "editor"
    config = Config(
        tmux_session=TmuxSessionConfig(
            shapes={"work": launch_config.Shape((f"touch {editor_marker}", ""), 1)},
            launch=launch_config.Settings(
                shape="work", presets={"test": launch_config.Preset(executable, ("--model", "old"))}
            ),
        ),
        places=PlacesConfig(roots=[PlaceRoot(tmp_path, path_of=f"echo {tmp_path}")]),
    )
    monkeypatch.setattr(cli, "load_config", lambda: config)
    path = store.briefs_dir() / "task.md"
    path.parent.mkdir(parents=True)
    path.write_text("# Task\n")
    parser = argparse.ArgumentParser()
    cli.setup_parser(parser.add_subparsers())
    args = passthrough.parse_args(
        parser,
        [
            "place",
            "open",
            "new",
            "--root",
            str(tmp_path),
            "--preset",
            "test",
            "--brief",
            str(path),
            "--detach",
            "--json",
            "--no-check",
            *(
                ["--", "--model", "new"]
                if use_separator
                else ["--lemon-arg=--model", "--lemon-arg=new"]
            ),
        ],
    )
    args.func(args)
    assert json.loads(capsys.readouterr().out)["error"] is None
    assert _wait_for(out)
    assert json.loads(out.read_text()) == [
        "--model",
        "old",
        "--model",
        "new",
        f"Task. Your task file is {path.resolve()}; read it all and do the work.",
    ]
    deadline = time.monotonic() + 30
    while not editor_marker.exists() and time.monotonic() < deadline:  # it runs in its own pane
        time.sleep(0.1)
    assert editor_marker.exists()
    with db.connect() as conn:
        [pending] = conn.execute("SELECT * FROM pending_briefs").fetchall()
    assert pending["tmux_window"] == "1"


def test_place_starts_a_preset_s_own_command_as_its_harness_on_the_chosen_model(
    monkeypatch,
    capsys,
    tmp_path,
    tmux,  # noqa: F811
):
    executable, out = _recorder(tmp_path)
    preset = launch_config.Preset("claude", ("--model", "old", "-v"), command=executable)
    config = Config(
        tmux_session=TmuxSessionConfig(launch=launch_config.Settings(presets={"test": preset})),
        places=PlacesConfig(roots=[PlaceRoot(tmp_path, path_of=f"echo {tmp_path}")]),
    )
    monkeypatch.setattr(cli, "load_config", lambda: config)
    parser = argparse.ArgumentParser()
    cli.setup_parser(parser.add_subparsers())
    asked = ["--preset", "test", "--model", "new", "--effort", "high", "--prompt", "go"]
    args = parser.parse_args(
        ["place", "open", "new", "--root", str(tmp_path), "--detach", "--no-check", *asked]
    )
    args.func(args)
    assert _wait_for(out)
    assert json.loads(out.read_text()) == ["--model", "new", "--effort", "high", "-v", "--", "go"]


def test_resume_uses_new_default_shape_without_starting_preset(monkeypatch, tmp_path):
    created = []
    monkeypatch.setattr(session, "create_session", lambda **kw: created.append(kw) or "")
    config = TmuxSessionConfig(
        shapes={"work": launch_config.Shape(("editor", ""), 1)},
        launch=launch_config.Settings(
            shape="work",
            default="test",
            presets={"test": launch_config.Preset("claude", ("--model", "custom"))},
        ),
    )
    assert (
        session.spawn_session(
            str(tmp_path), config, resume_argv=["claude", "--resume", "123"], attach=False
        )
        is None
    )
    assert created[0]["windows"] == ["editor", "claude --resume 123"]


def test_handoff_uses_the_same_preset_defaults(monkeypatch):
    config = Config(
        tmux_session=TmuxSessionConfig(
            launch=launch_config.Settings(
                presets={"small": launch_config.Preset("claude", ("--model", "small"))}
            )
        )
    )
    monkeypatch.setattr(handoff_launch, "load_config", lambda: config)
    assert handoff_launch.configured("small").line == "claude --model small"
