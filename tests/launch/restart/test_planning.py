import dataclasses
from pathlib import Path

import pytest

from lemonaid.config import BackendConfig, Config
from lemonaid.harness import launch_args
from lemonaid.inbox import db
from lemonaid.launch.restart import cli, coordinator, native, pane, planning, process, state
from lemonaid.restore import launch

from . import shared


@pytest.fixture
def prepared(tmp_path, monkeypatch):
    with db.connect() as conn:
        shared.setup(conn, tmp_path)
    target = dataclasses.replace(shared.TARGET, cwd=str(tmp_path))
    monkeypatch.setattr(pane, "locate", lambda *a: target)
    monkeypatch.setattr(pane, "exit_option", lambda *a: "")
    monkeypatch.setattr(process, "inspect", lambda *a: shared.ROOT)
    monkeypatch.setattr(process, "same", lambda *a: True)
    monkeypatch.setattr(
        process, "ancestry", lambda pid: [shared.SOURCE, shared.ROOT] if pid == 101 else []
    )
    monkeypatch.setattr(process, "on_tty", lambda *a: [shared.SOURCE, shared.ROOT])
    monkeypatch.setattr(process, "descendants", lambda *a: [])
    monkeypatch.setattr(
        launch_args, "argv", lambda pid: ["codex", "--no-daemon"] if pid == 101 else ["zsh"]
    )
    return target


def test_uses_existing_resume_builder_and_extra_instruction(prepared, monkeypatch):
    calls = []

    def resume(row, config, prompt, *, dedicated=False, flags=()):
        assert dedicated
        calls.append(prompt)
        return launch.Launch(
            prepared.cwd, 'custom-resume "$LEMONAID_PROMPT"', {"LEMONAID_PROMPT": prompt}, True
        )

    monkeypatch.setattr(launch, "launch", resume)
    with db.connect() as conn:
        result = planning.build(conn, shared.CHANNEL, Config())
    assert result["line"].startswith("custom-resume")
    assert "Rearm any watchers or other transient state" in calls[0]
    assert calls[0].endswith(planning.QUIET)
    assert "model" not in result and "settings" not in result


def test_an_unread_lemon_isn_t_asked_to_end_quiet(prepared, monkeypatch):
    prompts = []

    def resume(row, config, prompt, *, dedicated=False, flags=()):
        prompts.append(prompt)
        return launch.Launch(prepared.cwd, "codex", {}, True)

    monkeypatch.setattr(launch, "launch", resume)
    with db.connect() as conn:
        db.mark_unread_for_channel(conn, shared.CHANNEL)
        planning.build(conn, shared.CHANNEL, Config())
    assert prompts == [planning.PROMPT]


def test_onto_the_daemon_resumes_on_codex_s_shared_daemon(prepared, monkeypatch):
    carried = []

    def resume(row, config, prompt, *, dedicated=False, flags=()):
        carried.append(list(flags))
        return launch.Launch(prepared.cwd, "codex", {}, True)

    monkeypatch.setattr(launch, "launch", resume)
    monkeypatch.setattr(
        launch_args,
        "argv",
        lambda pid: ["codex", "--no-daemon", "-m", "small"] if pid == 101 else ["zsh"],
    )
    with db.connect() as conn:
        assert planning.build(conn, shared.CHANNEL, Config(), onto_daemon=True)["onto_daemon"]
    assert carried == [["-m", "small", "--remote", "unix://"]]


def test_a_lemon_already_on_the_daemon_isn_t_moved_onto_it(prepared, monkeypatch):
    monkeypatch.setattr(
        launch_args, "argv", lambda pid: ["codex", "--remote", "unix://"] if pid == 101 else ["zsh"]
    )
    with db.connect() as conn, pytest.raises(ValueError, match="already runs"):
        planning.build(conn, shared.CHANNEL, Config(), onto_daemon=True)


def test_refuses_stale_process_even_with_force(prepared, monkeypatch):
    monkeypatch.setattr(process, "same", lambda *a: False)
    with db.connect() as conn, pytest.raises(ValueError, match="no longer owns"):
        planning.build(conn, shared.CHANNEL, Config(), True)


def test_a_lemon_whose_shell_moved_resumes_in_its_recorded_directory(prepared, tmp_path):
    moved = shared.after_a_cd(tmp_path)

    with db.connect() as conn:
        assert planning.build(conn, shared.CHANNEL, Config())["cwd"] == moved


def test_a_directory_recorded_after_preflight_stops_the_restart(prepared, tmp_path, monkeypatch):
    def resume(row, config, prompt, *, dedicated=False, flags=()):
        return launch.Launch(row.metadata["cwd"], "claude", {}, True)

    monkeypatch.setattr(launch, "launch", resume)  # like Claude's, its line names no directory
    monkeypatch.setattr(process, "terminate", lambda *a: pytest.fail("it stopped the harness"))
    with db.connect() as conn:
        token = state.reserve(planning.build(conn, shared.CHANNEL, Config()))
    shared.after_a_cd(tmp_path)

    coordinator.run(token)

    assert "changed after preflight" in state.get(token)["error"]


def test_refuses_a_resume_command_that_leaves_the_recorded_directory(prepared):
    elsewhere = Config(
        backends={"codex": BackendConfig(resume_command="codex resume {session_id} --cd /")}
    )

    with db.connect() as conn, pytest.raises(ValueError, match="cannot resume here"):
        planning.build(conn, shared.CHANNEL, elsewhere)


def test_refuses_a_recorded_directory_that_is_gone(prepared, tmp_path):
    Path(shared.after_a_cd(tmp_path)).rmdir()

    with db.connect() as conn, pytest.raises(ValueError, match="cannot resume here"):
        planning.build(conn, shared.CHANNEL, Config())


def test_refuses_a_dead_pane_by_name(prepared, monkeypatch):
    dead = dataclasses.replace(prepared, dead=True)
    monkeypatch.setattr(pane, "locate", lambda *a: dead)

    with db.connect() as conn, pytest.raises(ValueError, match=f"pane {dead.pane} is dead"):
        planning.build(conn, shared.CHANNEL, Config(), True)


def test_refuses_unrelated_terminal_job(prepared, monkeypatch):
    monkeypatch.setattr(
        process,
        "on_tty",
        lambda *a: [shared.SOURCE, shared.ROOT, dataclasses.replace(shared.SOURCE, pid=999)],
    )
    with db.connect() as conn, pytest.raises(ValueError, match="Unrelated"):
        planning.build(conn, shared.CHANNEL, Config(), True)


def test_harness_owns_its_tool_shutdown(prepared, monkeypatch):
    tool = dataclasses.replace(shared.SOURCE, pid=999, parent=101, executable="sleep")
    monkeypatch.setattr(process, "on_tty", lambda *a: [shared.SOURCE, shared.ROOT, tool])
    monkeypatch.setattr(process, "descendants", lambda *a: [tool])
    with db.connect() as conn:
        assert planning.build(conn, shared.CHANNEL, Config(), True)["source"]["pid"] == 101


def test_non_force_refuses_known_mid_turn(prepared):
    with db.connect() as conn:
        conn.execute("UPDATE notifications SET turn_at = 123")
        conn.commit()
        with pytest.raises(ValueError, match="mid-turn"):
            planning.build(conn, shared.CHANNEL, Config())
        assert planning.build(conn, shared.CHANNEL, Config(), True)


def test_missing_binding_refuses_before_any_signal(prepared, monkeypatch):
    monkeypatch.setattr(native, "binding", lambda *a: None)
    with db.connect() as conn, pytest.raises(ValueError, match="fresh hook"):
        planning.build(conn, shared.CHANNEL, Config(), True)


def test_archived_partial_restart_reports_inspectable_operation(prepared, capsys):
    import argparse

    from lemonaid.messages import revive

    token = state.reserve(shared.plan())
    state.update(token, "partial", error="Unmanaged jobs remain")
    with db.connect() as conn:
        row = db.get_by_channel(conn, shared.CHANNEL, unread_only=False)
        db.archive(conn, row.id)
    hint = revive.revive(row, prepared.cwd, True, Config(), "").why
    assert f"--status {token} --json" in hint
    with db.connect() as conn, pytest.raises(ValueError, match=token):
        planning.build(conn, shared.CHANNEL, Config())
    cli._cmd(argparse.Namespace(status=token, json=True))
    assert token in capsys.readouterr().out
