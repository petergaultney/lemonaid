import textwrap
from pathlib import Path

from lemonaid.brief import attached
from lemonaid.config import Config
from lemonaid.inbox import db
from lemonaid.launch import command
from lemonaid.launch.restart import fresh
from lemonaid.lemon_facts import oversized

_ERROR = (
    "■ failed to read code-mode host hello: code-mode IPC frame length 68288512 "
    "exceeds 67108864 bytes"
)


def test_shows_matches_the_error_whatever_its_byte_counts():
    assert oversized.shows(_ERROR)
    assert oversized.shows(_ERROR.replace("68288512", "1").replace("67108864", "2"))


def test_shows_reads_through_color_codes():
    styled = _ERROR.replace("code-mode", "\x1b[1;31mcode-mode\x1b[0m")
    assert oversized.shows(styled)


def test_shows_reads_a_message_wrapped_across_lines():
    wrapped = _ERROR.replace("length 68288512 ", "length 68288512\n")
    assert oversized.shows(wrapped)


def test_shows_ignores_other_screens():
    assert not oversized.shows("code-mode host started\n> ")
    assert not oversized.shows("exceeds the limit of the frame length")


def test_shows_ignores_the_message_quoted_without_its_failure():
    assert not oversized.shows('the docs say "code-mode IPC frame length 1 exceeds 2 bytes"')


def test_fresh_line_starts_a_new_thread_with_the_model_and_no_resume():
    argv = [
        "/usr/local/bin/codex",
        "--model",
        "gpt-5",
        "--remote",
        "unix:///tmp/codex.sock",
        "resume",
        "01a17b24-839a-7d63-9c52-381669182a7e",
    ]
    line, environment = fresh.line(argv, Path("/tmp"), "Read the brief.", Config())
    assert "resume" not in line
    assert "01a17b24" not in line
    assert "--remote" not in line
    assert "gpt-5" in line
    assert environment == {command.PROMPT_VARIABLE: "Read the brief."}


def test_fresh_line_runs_on_its_own_server_from_a_shared_or_own_source():
    shared = ["codex", "--remote", "unix:///tmp/codex.sock", "resume", "abc"]
    own = ["codex", "--no-daemon", "resume", "abc"]
    for argv in (shared, own):
        line, _ = fresh.line(argv, Path("/tmp"), "", Config())
        assert command.unclaimable(line) == ""
        assert "--no-daemon" in line


def test_fresh_line_without_a_prompt_has_no_environment():
    _, environment = fresh.line(["codex", "--model", "gpt-5"], Path("/tmp"), "", Config())
    assert environment == {}


def test_fresh_line_refuses_a_command_line_without_codex():
    try:
        fresh.line(["node", "codex.js", "resume", "abc"], Path("/tmp"), "", Config())
    except ValueError as error:
        assert "codex" in str(error)
        return

    raise AssertionError("expected a ValueError")


def test_fresh_prompt_points_at_the_brief(tmp_path: Path):
    brief = tmp_path / "task.md"
    brief.write_text("---\ntype: Brief\n---\n# Fix the thing\n")
    assert fresh.prompt(None) == ""
    assert str(brief) in fresh.prompt(brief)


def test_started_in_pane_skips_rows_that_existed_before_even_without_a_window():
    with db.connect() as conn:
        db.add(conn, "claude:other", "", metadata={"tty": "/dev/ttys001"})
        db.add(conn, "codex:old", "", metadata={"tty": "/dev/ttys002"})
    with db.connect() as conn:
        before = attached.all_channels(conn)
        db.add(conn, "codex:new", "", metadata={"tty": "/dev/ttys002"})
    with db.connect() as conn:
        assert attached.started_in_pane(conn, "/dev/ttys002", before) == "codex:new"
        assert attached.started_in_pane(conn, "/dev/ttys001", before) == ""
        assert attached.started_in_pane(conn, "/dev/ttys002", attached.all_channels(conn)) == ""


def test_oversized_is_found_wrapped_at_any_width():
    for width in range(20, 90):
        wrapped = textwrap.fill(_ERROR, width=width, break_on_hyphens=False)
        assert oversized.shows(wrapped), width
