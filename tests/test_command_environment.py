"""What a lemon's command hands on when it starts something that serves every lemon."""

import argparse
import contextlib
import os
import shutil
import subprocess
import sys
import tempfile
import time
import types
from collections import abc
from pathlib import Path

import pytest

import lemonaid.watch.cli as watch_cli
from lemonaid.brief import attached, store
from lemonaid.front_end.tmux import (
    command,
    new_session,
    placement,
    relocation,
    restore,
    scratch,
)
from lemonaid.harness import command_environment, programs
from lemonaid.harness.codex import app_server, daemon
from lemonaid.inbox import db
from lemonaid.messages import service, tell_delivery
from lemonaid.places import teardown
from lemonaid.restore import run
from lemonaid.watch import (
    openclaw_scout,
    push_scout,
    scout_host,
    scout_roster,
    scout_start,
    wait_cli,
    wait_state,
    waiter_lock,
)

# conftest stubs these for each test.
_spawn = scout_start._spawn
_refusal = command_environment.refusal
_start_delivery = service.ensure_running

_LEMONS = {"LEMONAID_CHANNEL": "claude:x", "LEMONAID_LAUNCH_TOKEN": "t"}
_USERS = {"CODEX_HOME": "/u/codex", "CLAUDE_CONFIG_DIR": "/u/claude", "LANG": "C.UTF-8"}


def _command(harness) -> dict[str, str]:
    """What *harness* sets for a command."""
    return {
        **dict.fromkeys(harness.OWN, "x"),
        **{name: f"{start}_1" for name, start in harness.SHARED.items()},
        **harness.SETTINGS,
    }


@pytest.fixture(params=command_environment.HARNESSES, ids=lambda each: each.SESSION)
def given(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """The variables of the lemon whose command the test is, beside the user's own."""
    for each in command_environment.HARNESSES:
        for name in _command(each):
            monkeypatch.delenv(name, raising=False)
    variables = {**_command(request.param), **_LEMONS}
    for name, value in {**variables, **_USERS}.items():
        monkeypatch.setenv(name, value)
    return variables


def _parsed(shown: str) -> dict[str, str]:
    return dict(line.split("=", 1) for line in shown.splitlines() if "=" in line)


def _servers_environment() -> dict[str, str]:
    return _parsed(
        subprocess.run(
            ["tmux", "show-environment", "-g"], capture_output=True, text=True, check=True
        ).stdout
    )


def _assert_only_the_users(env: abc.Mapping[str, str], given: abc.Mapping[str, str]) -> None:
    assert not given.items() & env.items()
    assert _USERS.items() <= env.items()


def test_every_harness_with_a_session_variable_lists_what_it_sets():
    named = {each.session_variable for each in programs.every() if each.session_variable}

    assert named == {each.SESSION for each in command_environment.HARNESSES}


def test_a_setting_stays_outside_a_harness_s_command():
    env = {"NO_COLOR": "1", "GIT_EDITOR": "true", "TERM": "dumb"}

    assert command_environment.without(env) == env


@pytest.mark.parametrize("harness", command_environment.HARNESSES, ids=lambda each: each.SESSION)
def test_any_variable_of_a_harness_s_own_marks_its_settings(harness):
    """An older lemonaid dropped only the session's when it started a scout host."""
    for name in {*harness.OWN, *harness.SHARED}:
        env = {name: _command(harness)[name], **harness.SETTINGS, "EDITOR": "vi"}
        assert command_environment.without(env) == {"EDITOR": "vi"}, name


def test_an_agent_name_that_is_not_claude_code_s_stays():
    assert command_environment.without({"AI_AGENT": "mine"}) == {"AI_AGENT": "mine"}


def test_a_setting_the_user_made_differently_stays():
    env = {"CODEX_THREAD_ID": "t1", "PAGER": "less", "GIT_PAGER": "cat"}

    assert command_environment.without(env) == {"PAGER": "less"}


@pytest.fixture
def no_server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> abc.Iterator[Path]:
    """A private default tmux socket that no server listens on, without the user's tmux.conf."""
    if not shutil.which("tmux"):
        pytest.skip("needs tmux")

    sockets = Path(tempfile.mkdtemp(prefix="lma-", dir="/tmp"))
    for name in ("TMUX", "TMUX_PANE", "XDG_CONFIG_HOME"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("TMUX_TMPDIR", str(sockets))
    monkeypatch.setenv("HOME", str(tmp_path))
    yield sockets / f"tmux-{os.getuid()}" / "default"
    subprocess.run(["tmux", "kill-server"], capture_output=True)
    shutil.rmtree(sockets)


def _place_open_or_resume(socket: Path) -> None:
    assert new_session.build("work", "/tmp", [new_session.Window(0)]) == (0, "")


def _restore(socket: Path) -> None:
    spot = run.Spot("work:0", "", placement.Spot("work", 0, True, 0))
    assert restore.open_window(spot, "/tmp", {}, start=True)[1] == ""


def _move(socket: Path) -> None:
    socket.parent.mkdir(mode=0o700)
    relocation.ensure_session(str(socket), "work", "/tmp")


def _scratch(socket: Path) -> None:
    scratch._ensure_scratch_session()


@pytest.mark.parametrize("start", [_place_open_or_resume, _restore, _move, _scratch])
def test_a_tmux_server_started_by_a_lemon_s_command_gives_panes_none_of_its_environment(
    start: abc.Callable[[Path], None], no_server: Path, given: dict[str, str]
):
    start(no_server)

    _assert_only_the_users(_servers_environment(), given)


def test_a_scout_host_starts_with_none_of_the_starting_lemon_s_environment(
    given: dict[str, str], monkeypatch: pytest.MonkeyPatch
):
    started: list[dict[str, str]] = []
    monkeypatch.delenv(scout_start.NO_HOST, raising=False)
    monkeypatch.delenv("INVOCATION_ID", raising=False)
    monkeypatch.setenv("TMUX_PANE", "%1")
    monkeypatch.setattr(scout_start.subprocess, "Popen", lambda *_, env, **__: started.append(env))

    _spawn()

    [env] = started
    env = {**env, "CLAUDE_CONFIG_DIR": _USERS["CLAUDE_CONFIG_DIR"]}  # the host's is resolved
    _assert_only_the_users(env, given)
    assert "TMUX_PANE" not in env


def test_a_restarted_scout_host_drops_the_environment_it_kept(
    given: dict[str, str], monkeypatch: pytest.MonkeyPatch
):
    served: list[dict[str, str]] = []
    monkeypatch.setattr(os, "environ", dict(os.environ))
    monkeypatch.setattr(scout_host.inherited_children, "reap", lambda: None)
    monkeypatch.setattr(scout_host, "serve", lambda services: served.append(dict(os.environ)) or 0)

    assert scout_host._main(()) == 0

    _assert_only_the_users(served[0], given)


def test_a_codex_daemon_starts_with_none_of_the_starting_lemon_s_environment(
    given: dict[str, str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    codex = tmp_path / "codex"
    codex.write_text(f"#!/bin/sh\nenv > {tmp_path}/env\n")
    codex.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("TMUX_PANE", "%1")
    monkeypatch.delenv(app_server.NO_APP_SERVER, raising=False)

    daemon._start()

    env = _parsed((tmp_path / "env").read_text())
    _assert_only_the_users(env, given)
    assert "TMUX_PANE" not in env


def test_a_delivery_service_starts_with_none_of_the_starting_lemon_s_environment(
    given: dict[str, str], monkeypatch: pytest.MonkeyPatch
):
    started: list[dict[str, str]] = []
    monkeypatch.setenv("TMUX_PANE", "%1")
    monkeypatch.setattr(service.subprocess, "Popen", lambda *_, env, **__: started.append(env))

    _start_delivery()

    [env] = started
    _assert_only_the_users(env, given)
    assert "TMUX_PANE" not in env


@pytest.fixture
def _sandboxed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(command_environment, "refusal", _refusal)
    monkeypatch.setenv("CODEX_SANDBOX", "seatbelt")


@pytest.mark.parametrize("harness", command_environment.HARNESSES, ids=lambda each: each.SANDBOX)
def test_a_server_is_refused_only_inside_a_harness_s_sandbox(harness):
    assert "outside the sandbox" in _refusal({harness.SANDBOX: "1"}, "a tmux server")
    assert _refusal({harness.SESSION: "s1", harness.SANDBOX: ""}, "a tmux server") == ""


@pytest.mark.usefixtures("_sandboxed")
def test_a_sandboxed_command_starts_no_tmux_server_and_says_why(no_server: Path):
    _, why = new_session.build("work", "/tmp", [new_session.Window(0)])

    assert "run this command outside the sandbox" in why
    assert not no_server.exists()


@pytest.fixture
def _tmux_3_1(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """tmux before 3.2 has no `-N`."""
    older = tmp_path / "bin" / "tmux"
    older.parent.mkdir()
    older.write_text(
        '#!/bin/sh\n[ "$1" = -N ] && { echo "usage: tmux [-2CluvV]" >&2; exit 1; }\n'
        f'exec {shutil.which("tmux")} "$@"\n'
    )
    older.chmod(0o755)
    monkeypatch.setenv("PATH", f"{older.parent}{os.pathsep}{os.environ['PATH']}")


@pytest.mark.usefixtures("_sandboxed")
def test_a_sandboxed_command_makes_a_session_on_a_server_that_runs(no_server: Path):
    subprocess.run(["tmux", "new-session", "-d", "-s", "there"], check=True)

    assert new_session.build("work", "/tmp", [new_session.Window(0)]) == (0, "")
    assert "sandbox" not in new_session.build("work", "/tmp", [new_session.Window(0)])[1]


@pytest.mark.usefixtures("_sandboxed", "_tmux_3_1")
def test_a_sandboxed_command_on_an_older_tmux_only_does_what_starts_no_server(no_server: Path):
    subprocess.run(["tmux", "new-session", "-d", "-s", "there"], check=True)

    assert "outside the sandbox" in command.run(["new-session", "-d", "-s", "work"]).stderr
    assert command.run(["list-sessions", "-F", "#S"]).stdout.split() == ["there"]


@pytest.mark.usefixtures("_sandboxed")
def test_a_sandboxed_command_says_why_when_the_server_exits_under_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    tmux = tmp_path / "tmux"
    tmux.write_text('#!/bin/sh\necho "server exited unexpectedly" >&2\nexit 1\n')
    tmux.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")

    assert "outside the sandbox" in command.run(["new-session", "-d"]).stderr


@pytest.mark.usefixtures("_sandboxed")
def test_a_server_that_ends_just_before_a_sandboxed_command_is_not_started_again(
    no_server: Path, capfd: pytest.CaptureFixture[str]
):
    """Each command says so to tmux itself, since a server it had looked for could end since."""
    subprocess.run(["tmux", "new-session", "-d", "-s", "work"], check=True)
    assert command.run(["list-sessions"]).returncode == 0
    subprocess.run(["tmux", "kill-server"], check=True)

    with pytest.raises(subprocess.CalledProcessError) as failed:
        command.run(["new-session", "-d"], check=True)
    assert "outside the sandbox" in failed.value.stderr
    with pytest.raises(subprocess.CalledProcessError):
        command.attach("work")
    assert "outside the sandbox" in capfd.readouterr().err
    with pytest.raises(SystemExit) as exited:
        command.become(["attach-session", "-t", "work"])
    assert exited.value.code
    assert "outside the sandbox" in capfd.readouterr().err

    assert subprocess.run(["tmux", "list-sessions"], capture_output=True).returncode


@pytest.mark.usefixtures("_sandboxed", "no_server")
def test_a_toss_that_cannot_start_its_reaper_says_why():
    assert "outside the sandbox" in (teardown._spawn_reaper("work", [], Path("/tmp")) or "")


def _attach_and_wait(target: str) -> None:
    with pytest.raises(subprocess.CalledProcessError):
        command.attach(target)


def _attach_for_good(target: str) -> None:
    code = f"from {command.__name__} import become; become(['attach-session', '-t', {target!r}])"
    sandboxes = {each.SANDBOX for each in command_environment.HARNESSES}
    env = {k: v for k, v in os.environ.items() if k not in sandboxes}
    done = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True)
    assert "find session" in done.stderr


@pytest.mark.parametrize("attach", [_attach_and_wait, _attach_for_good])
def test_an_attach_that_starts_the_server_gives_it_none_of_the_lemon_s_environment(
    attach: abc.Callable[[str], None], no_server: Path, given: dict[str, str]
):
    """The server ended after it was listed, and starts a session from the user's config."""
    Path.home().joinpath(".tmux.conf").write_text("new-session -d -s configured\n")

    attach("gone")

    _assert_only_the_users(_servers_environment(), given)


@pytest.mark.usefixtures("_sandboxed")
def test_a_sandboxed_command_starts_no_scout_host(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv(scout_start.NO_HOST, raising=False)
    monkeypatch.setattr(scout_start.subprocess, "Popen", lambda *_, **__: pytest.fail("started"))

    _spawn()

    assert not scout_roster._starting_path().exists()  # nothing makes others wait for it


_LEMON = "task.IndexElf"


def _codex_lemon() -> None:
    brief = store.briefs_dir() / "task.md"
    brief.parent.mkdir(parents=True)
    brief.write_text(f"# task\n\nBrief-ID: {_LEMON}\n")
    with db.connect() as conn:
        db.add(conn, "codex:test", "", metadata={})
        attached.attach(conn, "codex:test", brief)


def _busy_codex() -> tell_delivery.Recipient:
    _codex_lemon()
    with db.connect() as conn:
        db.start_turn(conn, "codex:test", "", time.time(), seen=True)
        return tell_delivery.by_id(conn, _LEMON)


@pytest.fixture
def _no_delivery_starts(monkeypatch: pytest.MonkeyPatch, _sandboxed: None) -> None:
    """A sandboxed `tell` asks for a delivery service for real."""
    monkeypatch.setattr(service, "ensure_running", _start_delivery)
    monkeypatch.setattr(service.subprocess, "Popen", lambda *_, **__: pytest.fail("started"))


def _sent(to: tell_delivery.Recipient) -> tell_delivery.Delivery:
    return tell_delivery.deliver(to, "hello", "claude:sender", wake_it=False)


@pytest.mark.usefixtures("_no_delivery_starts")
@pytest.mark.parametrize("running", [False, True])
def test_a_sandboxed_tell_starts_no_delivery_service_and_says_when_a_busy_codex_gets_it(
    running: bool,
):
    to = _busy_codex()

    with service._try_lock() if running else contextlib.nullcontext():
        sent = _sent(to)

    assert sent.will_read and sent.state == "mid-turn"
    assert ("once its turn ends" in sent.line) == (not running)
    assert ("the delivery service queues" in sent.line) == running


@pytest.mark.usefixtures("_no_delivery_starts")
def test_a_sandboxed_tell_promises_nothing_from_a_turn_that_ended_before_it_was_queued():
    """That turn's end looked for mail before there was any, so it starts no service for it."""
    to = _busy_codex()
    with db.connect() as conn:
        db.record_turn_end(conn, "codex:test", "", time.time(), interrupted=False)

    sent = _sent(to)

    assert (sent.will_read, sent.state) == (False, "deaf")
    assert "turn ends" not in sent.line
    assert "`lemonaid mailbox deliver` run outside the sandbox" in sent.line


def _push_from_codex(monkeypatch: pytest.MonkeyPatch) -> int:
    """`watch --self --push` for a Codex lemon."""
    _codex_lemon()
    parser = argparse.ArgumentParser()
    watch_cli.setup_parser(parser.add_subparsers(dest="command"))
    return wait_cli.run(parser.parse_args(["watch", "--self", "--codex-thread", "test", "--push"]))


def _push_from_openclaw(monkeypatch: pytest.MonkeyPatch) -> int:
    return openclaw_scout.start("openclaw:s", _LEMON, "/")


def _push_from_claude(monkeypatch: pytest.MonkeyPatch) -> int:
    monkeypatch.setattr(push_scout, "session", lambda *_: types.SimpleNamespace(cwd="/"))
    monkeypatch.setattr(push_scout, "problem", lambda session: "")
    monkeypatch.setattr(push_scout, "_hosted", lambda *_: False)
    return push_scout.start("s", _LEMON)


@pytest.fixture
def _no_scout_arms(monkeypatch: pytest.MonkeyPatch, _sandboxed: None) -> None:
    """A sandboxed command asks for a host for real, and no scout comes of it."""
    monkeypatch.setattr(scout_start, "_spawn", _spawn)
    monkeypatch.delenv(scout_start.NO_HOST)
    monkeypatch.setattr(scout_start.subprocess, "Popen", lambda *_, **__: pytest.fail("started"))
    monkeypatch.setattr(wait_state, "is_armed", lambda lemon_id, grace=0: False)


def _held(path: Path) -> contextlib.AbstractContextManager:
    path.parent.mkdir(parents=True, exist_ok=True)
    return waiter_lock.acquire(path)


@pytest.mark.usefixtures("_no_scout_arms")
@pytest.mark.parametrize("push", [_push_from_codex, _push_from_openclaw, _push_from_claude])
@pytest.mark.parametrize("host", ["none", "running", "restarting"])
def test_a_sandboxed_push_blames_the_sandbox_only_when_no_host_runs(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    push: abc.Callable[[pytest.MonkeyPatch], int],
    host: str,
):
    if host == "restarting":
        scout_roster.mark_restarting()
    with _held(scout_roster.host_lock_path()) if host == "running" else contextlib.nullcontext():
        assert push(monkeypatch) == 2

    out = capsys.readouterr().out
    assert out.startswith("not started: ")
    assert ("run this command outside the sandbox" in out) == (host == "none")
    assert ("did not take its lock" in out) == (host != "none")


@pytest.mark.usefixtures("_no_scout_arms")
@pytest.mark.parametrize("push", [_push_from_codex, _push_from_openclaw])
def test_a_sandboxed_push_that_asked_for_no_host_does_not_blame_the_sandbox(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    push: abc.Callable[[pytest.MonkeyPatch], int],
):
    with _held(wait_state.lock_path(_LEMON).with_suffix(".start.lock")):  # another is starting it
        assert push(monkeypatch) == 2

    out = capsys.readouterr().out
    assert "did not take its lock" in out and "sandbox" not in out


@pytest.mark.usefixtures("_sandboxed")
def test_a_scout_host_in_a_sandbox_stops_instead_of_restarting(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(scout_host.process_table, "sandboxed", lambda: True)
    monkeypatch.setattr(scout_host, "serve", lambda services: pytest.fail("served"))

    assert scout_host._main(()) == 1


@pytest.mark.usefixtures("_sandboxed")
def test_a_sandboxed_command_starts_no_codex_daemon(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv(app_server.NO_APP_SERVER, raising=False)
    monkeypatch.setattr(daemon.shutil, "which", lambda _: "/no/codex")

    with pytest.raises(daemon.Unreachable, match="outside the sandbox"):
        daemon._start()
