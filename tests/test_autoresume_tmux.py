"""Bringing a lemon back goes to the tmux server it was recorded on, and never types into a dialog."""

import dataclasses
import os
import shutil
import subprocess
import time
import types
from pathlib import Path

import pytest

from lemonaid import messages_config
from lemonaid.config import BackendConfig, Config
from lemonaid.front_end.tmux import submit
from lemonaid.inbox import db
from lemonaid.messages import autoresume_tmux, wake

_IDLE = "✻ Worked for 8s\n\n────────\n\u276f \n────────\n  status line\n"
_DIALOG = "Do you want to proceed?\n\u276f 1. Yes\n  2. No\n"


def _claude(composer: str) -> str:
    """The bottom of an idle Claude 2.1.331 pane captured with `capture-pane -e`, scrubbed."""
    return (
        "\x1b[38;5;246m✻\x1b[39m \x1b[38;5;246mChurned for 59s · done 11:49 AM\x1b[39m\n"
        "\x1b[38;5;246m⏺\x1b[39m \x1b[38;5;246mCompacted\x1b[39m \x1b[38;5;246mwhile\x1b[39m"
        " \x1b[38;5;246midle,\x1b[39m \x1b[38;5;246mbefore the prompt cache expired\x1b[39m\n"
        "\x1b[38;5;244m──────\x1b[39m \x1b[38;5;244mreview\x1b[39m \x1b[38;5;244m─\n"
        f"{composer}\n"
        "\x1b[38;5;244m────────\n"
        "\x1b[39m  \x1b[38;5;214m<11:49:01\x1b[39m \x1b[31m59.9s\x1b[38;5;246m>\x1b[39m"
        "                \x1b[38;5;114m✔\x1b[39m \x1b[38;5;114mUpdate\x1b[39m"
        " \x1b[38;5;114minstalled\x1b[39m \x1b[38;5;114m·\x1b[39m \x1b[38;5;114mRestart\x1b[39m"
        " \x1b[38;5;114mto\x1b[39m \x1b[38;5;114mupdate\x1b[39m\n"
        "  \x1b[38;5;220m⏵⏵\x1b[39m \x1b[38;5;220mauto mode on\x1b[39m                "
        "\x1b[38;5;114m\x1b]8;id=17948hr;https://example.invalid/session?from=cli\x1b\\/rc"
        "\x1b[39m\x1b]8;;\x1b\\\n"
    )


def _codex(composer: str) -> str:
    """The bottom of an idle Codex pane captured with `capture-pane -e`, scrubbed."""
    return (
        "\x1b[1;2m\u203a \x1b[0m\x1b[48;5;8mmail from a lemon\n"
        "\n"
        f"{composer}\n"
        "\n"
        "  \x1b[2mgpt-5.5 high · ~/work\x1b[0m\n"
    )


def _row(**metadata) -> db.Notification:
    return db.Notification(
        id=1,
        channel="claude:abc12345",
        message="",
        metadata={"tmux_socket": "/tmp/other.sock", **metadata},
    )


@pytest.fixture
def tmux(monkeypatch) -> types.SimpleNamespace:
    """Every tmux command run, answered as a server showing `screen` would."""
    seen = types.SimpleNamespace(calls=[], screen=_IDLE)

    def run(argv, **kwargs):
        seen.calls.append(argv)
        out = {"new-window": "%9\n", "capture-pane": seen.screen}.get(argv[3], "")
        return subprocess.CompletedProcess(argv, 0, out, "")

    monkeypatch.setattr(autoresume_tmux.subprocess, "run", run)
    monkeypatch.setattr(autoresume_tmux.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(
        autoresume_tmux.navigation, "get_pane_for_tty", lambda tty, socket: ("work", "%3")
    )
    seen.running = {"abc12345-full": {"/dev/ttys5"}}  # whose process runs on which tty
    monkeypatch.setattr(autoresume_tmux.owners, "running", lambda: seen.running)
    return seen


def test_start_opens_a_window_on_the_recorded_server_and_types_the_resume(tmux, tmp_path):
    why = autoresume_tmux.start(
        _row(tmux_session="work", cwd=str(tmp_path), session_id="abc12345-full"), Config()
    )

    assert why == ""
    assert tmux.calls[0][:6] == ["tmux", "-S", "/tmp/other.sock", "new-window", "-d", "-t"]
    assert tmux.calls[0][6] == "=work:"
    assert tmux.calls[1][:6] == ["tmux", "-S", "/tmp/other.sock", "send-keys", "-t", "%9"]
    assert "lemonaid claude resume abc12345-full" in tmux.calls[1][6]


def test_start_resumes_in_the_pane_recreate_held_for_it(tmux, tmp_path):
    why = autoresume_tmux.start(
        _row(tmux_session="work", cwd=str(tmp_path), session_id="abc12345-full"),
        Config(),
        held="%4",
    )

    assert why == ""
    commands = [call[3] for call in tmux.calls]
    assert "new-window" not in commands
    assert tmux.calls[0][3:8] == ["respawn-pane", "-k", "-t", "%4", "-c"]
    assert tmux.calls[1][3:6] == ["send-keys", "-t", "%4"]


def test_start_without_a_held_pane_never_restarts_an_existing_window(tmux, tmp_path):
    autoresume_tmux.start(
        _row(tmux_session="work", cwd=str(tmp_path), session_id="abc12345-full"), Config()
    )

    assert "respawn-pane" not in [call[3] for call in tmux.calls]


def test_start_without_a_recorded_session_says_so():
    assert autoresume_tmux.start(_row(cwd="/tmp"), Config()) == "no tmux session is recorded for it"


def test_prompt_types_and_submits_in_the_recorded_pane_on_its_server(tmux):
    assert (
        autoresume_tmux.prompt(_row(tty="/dev/ttys5", session_id="abc12345-full"), Config()) == ""
    )

    sent = [call for call in tmux.calls if call[3] == "send-keys"]
    assert all(
        call[:6] == ["tmux", "-S", "/tmp/other.sock", "send-keys", "-t", "%3"] for call in sent
    )
    assert sent[0][6:] == ["-l", "--", wake.PROMPT]
    assert sent[1][6:] == ["Enter"]


def test_prompt_types_each_line_break_as_ctrl_j(tmux):
    autoresume_tmux.prompt(
        _row(tty="/dev/ttys5", session_id="abc12345-full"), Config(), "one\r\n\ntwo"
    )

    typing = next(call for call in tmux.calls if call[3] == "send-keys")
    assert typing[3:] == [
        *["send-keys", "-t", "%3", "-l", "--", "one", ";"],
        *["send-keys", "-t", "%3", "C-j", ";"],
        *["send-keys", "-t", "%3", "C-j", ";"],
        *["send-keys", "-t", "%3", "-l", "--", "two"],
    ]


@pytest.mark.skipif(shutil.which("tmux") is None, reason="needs tmux")
@pytest.mark.parametrize(
    "text",
    [
        pytest.param("changes:\n- first\n- second", id="list-items"),
        pytest.param("one;\ntwo;", id="trailing-semicolons"),
        pytest.param("a;;\n\\;\nb\\;", id="semicolon-runs-and-backslashes"),
        pytest.param("-l\n--\n;", id="lines-that-look-like-options"),
    ],
)
def test_typing_delivers_exactly_the_text_through_a_real_tmux(tmp_path, text):
    received = tmp_path / "received"
    base = ["tmux", "-f", "/dev/null", "-L", f"lemonaid-typing-{os.getpid()}"]
    subprocess.run(
        [
            *base,
            *["new-session", "-d", "-s", "t", "-x", "80", "-y", "20"],
            f"stty raw -echo; head -c {len(text.encode())} > {received}",
        ],
        check=True,
    )
    try:
        time.sleep(0.5)  # the pane must be in raw mode before the text arrives
        subprocess.run([*base, *autoresume_tmux._typing("t", text)], check=True)
        for _ in range(50):
            if received.exists() and received.read_text() == text:
                break

            time.sleep(0.1)
    finally:
        subprocess.run([*base, "kill-server"], capture_output=True)

    assert received.read_text() == text


@pytest.mark.parametrize(
    ("channel", "text", "key"),
    [
        pytest.param("codex:abc12345", "/daybreak", "Enter", id="codex-slash"),
        pytest.param("codex:abc12345", "hello", "C-Enter", id="codex-plain"),
        pytest.param("claude:abc12345", "/cost", "C-Enter", id="claude-slash"),
    ],
)
def test_prompt_submits_a_codex_slash_command_with_enter(tmux, channel, text, key):
    config = Config(
        backends={
            "codex": BackendConfig(submit_key="C-Enter"),
            "claude": BackendConfig(submit_key="C-Enter"),
        }
    )
    row = dataclasses.replace(_row(tty="/dev/ttys5", session_id="abc12345"), channel=channel)
    tmux.running = {"abc12345": {"/dev/ttys5"}}

    assert autoresume_tmux.prompt(row, config, text) == ""

    sent = [call for call in tmux.calls if call[3] == "send-keys"]
    assert sent[1][6:] == submit.key_args(key)


@pytest.mark.parametrize(
    ("running", "why"),
    [
        pytest.param({"other-lemon": {"/dev/ttys5"}}, "runs another lemon", id="another-lemon"),
        pytest.param(None, "couldn't confirm", id="unknown"),
    ],
)
def test_prompt_never_types_into_a_terminal_this_lemon_does_not_run_in(tmux, running, why):
    """ttys are reused: the harness on a dead lemon's old terminal can be another lemon."""
    tmux.running = running

    assert why in autoresume_tmux.prompt(_row(tty="/dev/ttys5"), Config())
    assert not [call for call in tmux.calls if call[3] == "send-keys"]


def test_prompt_types_under_a_faint_suggestion_in_a_styled_capture(tmux):
    tmux.screen = _claude("\x1b[39m\u276f\xa0\x1b[2mI ticked the drafts, post them\x1b[0m")

    assert (
        autoresume_tmux.prompt(_row(tty="/dev/ttys5", session_id="abc12345-full"), Config()) == ""
    )
    assert next(call for call in tmux.calls if call[3] == "capture-pane")[3:6] == [
        "capture-pane",
        "-p",
        "-e",
    ]


def test_prompt_refuses_a_pane_showing_a_dialog(tmux):
    tmux.screen = _DIALOG

    why = autoresume_tmux.prompt(_row(tty="/dev/ttys5", session_id="abc12345-full"), Config())

    assert "doesn't show an empty prompt" in why
    assert not [call for call in tmux.calls if call[3] == "send-keys"]


@pytest.mark.parametrize(
    ("screen", "ready"),
    [
        (_IDLE, True),
        (_DIALOG, False),
        ("\u276f half a draft\n", False),
        ("\u203a Ask Codex to do anything, then explain\n", False),
        ("\u203a \x1b[2mAsk Codex to do anything\x1b[0m, then explain\n", False),
        ("$ \n", False),
        pytest.param(_claude("\x1b[39m\u276f\xa0"), True, id="claude-empty"),
        pytest.param(
            _claude("\x1b[39m\u276f\xa0\x1b[2mI ticked the drafts, post them\x1b[0m"),
            True,
            id="claude-faint-suggestion",
        ),
        pytest.param(
            _claude("\x1b[39m\u276f\xa0\x1b[38;5;153m/effort\x1b[39m medium"),
            False,
            id="claude-draft",
        ),
        pytest.param(
            _claude("\x1b[39m\u276f\xa0\x1b[38;5;2mgreen draft\x1b[39m"),
            False,
            id="color-2-not-faint",
        ),
        pytest.param(
            _claude("\x1b[39m\u276f\xa0\x1b[38;2;2;2;2mrgb draft\x1b[39m"),
            False,
            id="rgb-2-not-faint",
        ),
        pytest.param(
            _claude("\x1b[39m\u276f\xa0\x1b[38:2::12:34:2mrgb draft\x1b[0m"),
            False,
            id="colon-rgb-2-not-faint",
        ),
        pytest.param(
            _claude("\x1b[39m\u276f\xa0\x1b[2mfaint\x1b[22m then typed"), False, id="faint-ended"
        ),
        pytest.param(
            _codex("\x1b[1m\u203a\x1b[0m \x1b[2mAsk Codex to do anything\x1b[0m"),
            True,
            id="codex-empty",
        ),
        pytest.param(
            _codex("\x1b[1m\u203a\x1b[0m \x1b[2mExplain this codebase\x1b[0m"),
            True,
            id="codex-other-placeholder",
        ),
        pytest.param(_codex("\x1b[1m\u203a\x1b[0m half a draft"), False, id="codex-draft"),
        pytest.param(
            _claude("\x1b[39m\u276f\xa0\n  second line of a draft"), False, id="first-line-empty"
        ),
        pytest.param(
            "\x1b[1mIs\x1b[0m \x1b[1mthis\x1b[0m a project you created or one you trust?\n"
            "\x1b[39m\u276f\xa0\n",
            False,
            id="styled-trust-dialog",
        ),
    ],
)
def test_ready_for_input(screen, ready):
    assert autoresume_tmux.ready_for_input(screen) is ready


def test_a_dialog_quoted_in_the_conversation_does_not_block_an_empty_composer():
    screen = (Path(__file__).parent / "fixtures" / "claude_quoting_trust_dialog.txt").read_text()

    assert "Trust this folder?" in screen
    assert autoresume_tmux.ready_for_input(screen) is True


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("on", {"claude", "codex"}),
        ("off", set()),
        ("claude", {"claude"}),
        (False, set()),
        ("sometimes", {"claude", "codex"}),
    ],
)
def test_autoresume_setting(raw, expected):
    assert messages_config.parse({"autoresume": raw}).autoresume == expected


def test_prompt_refuses_a_terminal_another_lemon_shares(tmux):
    """A lemon suspended with ^Z keeps its tty while another runs in front of it."""
    tmux.running = {"abc12345-full": {"/dev/ttys5"}, "in-front": {"/dev/ttys5"}}

    why = autoresume_tmux.prompt(_row(tty="/dev/ttys5", session_id="abc12345-full"), Config())

    assert "couldn't confirm" in why
    assert not [call for call in tmux.calls if call[3] == "send-keys"]
