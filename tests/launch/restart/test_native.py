import dataclasses

from lemonaid.harness.codex import processes
from lemonaid.launch.restart import native, process

from . import shared


def test_hook_records_only_matching_native_process_ownership(monkeypatch):
    monkeypatch.setattr(process, "ancestry", lambda *a: [shared.SOURCE, shared.ROOT])
    monkeypatch.setattr(native.launch_args, "argv", lambda pid: ["codex", "-m", "gpt-5"])
    native.observe({"session_id": shared.SESSION}, "codex")
    assert native.binding(shared.CHANNEL) == {
        "session_id": shared.SESSION,
        "identity": dataclasses.asdict(shared.SOURCE),
        "argv": ["codex", "-m", "gpt-5"],
    }
    assert native.recorded_argv(shared.CHANNEL) == ["codex", "-m", "gpt-5"]
    native.observe({"session_id": shared.SESSION}, "claude")
    assert native.binding("claude:" + shared.SESSION[:8]) is None


def test_unavailable_process_inspection_does_not_break_normal_hooks(monkeypatch):
    def denied(*a):
        raise PermissionError("test sandbox")

    monkeypatch.setattr(process, "ancestry", denied)
    native.observe({"session_id": shared.SESSION}, "codex")
    assert native.binding(shared.CHANNEL) is None


def test_a_hook_under_codex_s_daemon_records_the_terminal_not_the_daemon(monkeypatch):
    daemon = dataclasses.replace(shared.SOURCE, pid=7, tty="??")
    terminal = dataclasses.replace(shared.SOURCE, pid=8, tty="ttys009")
    monkeypatch.setattr(process, "ancestry", lambda *a: [daemon])
    monkeypatch.setattr(process, "inspect", lambda pid: terminal if pid == 8 else None)
    monkeypatch.setattr(
        native.launch_args,
        "argv",
        lambda pid: (
            ["codex", "app-server", "--listen", "unix://"]
            if pid == 7
            else ["codex", "resume", shared.SESSION]
        ),
    )
    monkeypatch.setattr(
        processes,
        "running",
        lambda: [processes.Running(shared.SESSION, "ttys009", "codex", 8, terminal.started)],
    )

    native.observe({"session_id": shared.SESSION}, "codex")

    assert native.binding(shared.CHANNEL)["identity"] == dataclasses.asdict(terminal)


def test_a_hook_under_codex_s_daemon_with_no_terminal_records_nothing(monkeypatch):
    daemon = dataclasses.replace(shared.SOURCE, pid=7, tty="??")
    monkeypatch.setattr(process, "ancestry", lambda *a: [daemon])
    monkeypatch.setattr(native.launch_args, "argv", lambda pid: ["codex", "app-server"])
    monkeypatch.setattr(processes, "running", lambda: [])

    native.observe({"session_id": shared.SESSION}, "codex")

    assert native.binding(shared.CHANNEL) is None
