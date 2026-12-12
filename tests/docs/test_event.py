"""`lemonaid hooks docs-event`, as a harness's own plugin calls it."""

import io
import json

import pytest

from lemonaid import cli
from lemonaid.docs import index, lemons, paths

from .shared import configure, doc

_SESSION = "chat:ada:1"


@pytest.fixture(autouse=True)
def root(tmp_path, monkeypatch):
    root = tmp_path / "docs"
    doc(root, "packages/core.md", {"package-for": [{}]})
    doc(root, "packages/mine.md", {"package-for": [{"harness": "loom"}]})
    doc(root, "packages/others.md", {"package-for": [{"not": {"harness": "loom"}}]})
    doc(root, "voice.md", {"package": "core"}, "Write plainly.\n")
    doc(root, "loom.md", {"package": "mine"}, "Answer in the thread.\n")
    doc(root, "tmux.md", {"package": "others"}, "Open a tmux window.\n")
    doc(root, "ideas.md", {"load-when": [{"prompt": r"\bbrainstorm\b"}]}, "List three ideas.\n")
    release = {"load-when": [{"command": r"^make release\b", "before": True}]}
    doc(root, "release.md", release, "Tag first.\n")
    doc(root, "new.md", {"load-when": [{"create": "*.toml"}]}, "Name the new file's owner.\n")
    configure([root], 'mode = "packages"\n')
    index.build([root], paths.index())
    monkeypatch.setattr(lemons, "attached_brief", lambda harness, session: "")
    monkeypatch.setattr(lemons, "kin", lambda lemon_id: ((), ()))
    return root


def _event(monkeypatch, capsys, event: dict, harness: str = "loom") -> dict:
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"session": _SESSION, **event})))
    monkeypatch.setattr("sys.argv", ["lemonaid", "hooks", "docs-event", "--harness", harness])
    cli.main()
    out = capsys.readouterr().out
    return json.loads(out) if out else {}


def _turn(monkeypatch, capsys, transcript: str = "t1", prompt: str = "") -> str:
    event = {"event": "turn", "transcript": transcript, "cwd": "/tmp", "prompt": prompt}
    return _event(monkeypatch, capsys, event)["context"]


def test_a_window_begins_with_the_harness_packages_and_later_turns_get_only_whats_new(
    monkeypatch, capsys
):
    first = _turn(monkeypatch, capsys)

    assert "Write plainly." in first and "Answer in the thread." in first
    assert "Open a tmux window." not in first
    assert _turn(monkeypatch, capsys) == ""
    assert "List three ideas." in _turn(monkeypatch, capsys, prompt="let's brainstorm")


def test_a_restart_or_a_new_transcript_begins_a_new_window(monkeypatch, capsys):
    _turn(monkeypatch, capsys)

    _event(monkeypatch, capsys, {"event": "restart"})
    assert "Write plainly." in _turn(monkeypatch, capsys)
    assert "Write plainly." in _turn(monkeypatch, capsys, transcript="t2")


def test_a_before_trigger_refuses_a_command_once(monkeypatch, capsys):
    _turn(monkeypatch, capsys)
    call = {"event": "tool", "cwd": "/tmp", "commands": ["cd repo && make release"]}

    refused = _event(monkeypatch, capsys, call)
    assert "Tag first." in refused["refusal"]

    assert _event(monkeypatch, capsys, call)["refusal"] == ""


def test_a_created_file_gives_its_create_doc_relative_to_cwd(monkeypatch, capsys, tmp_path):
    _turn(monkeypatch, capsys)

    given = _event(
        monkeypatch,
        capsys,
        {"event": "tool", "cwd": str(tmp_path), "written": ["a.toml"], "created": ["a.toml"]},
    )

    assert "Name the new file's owner." in given["context"]


def test_an_event_without_a_session_gives_nothing(monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"event": "turn"})))
    monkeypatch.setattr("sys.argv", ["lemonaid", "hooks", "docs-event", "--harness", "loom"])
    cli.main()

    assert json.loads(capsys.readouterr().out) == {"context": "", "refusal": ""}


def test_sessions_whose_names_join_the_same_way_keep_their_own_windows(monkeypatch, capsys):
    turn = {"event": "turn", "transcript": "t1", "cwd": "/tmp", "prompt": ""}
    first = {**turn, "session": "chat-1"}
    second = {**turn, "session": "1"}

    assert "Write plainly." in _event(monkeypatch, capsys, first, harness="loom")["context"]
    assert "Write plainly." in _event(monkeypatch, capsys, second, harness="loom-chat")["context"]


def test_sessions_differing_only_in_case_keep_their_own_windows(monkeypatch, capsys):
    turn = {"event": "turn", "transcript": "t1", "cwd": "/tmp", "prompt": ""}

    assert (
        "Write plainly." in _event(monkeypatch, capsys, {**turn, "session": "thread-A"})["context"]
    )
    assert (
        "Write plainly." in _event(monkeypatch, capsys, {**turn, "session": "thread-a"})["context"]
    )
