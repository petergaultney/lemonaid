"""A Codex on the shared daemon gets its thread loaded with its settings before it resumes."""

from pathlib import Path

from lemonaid.restore import launch


def test_a_hosted_resume_loads_its_thread_with_the_roots_its_terminal_can_t_pass(monkeypatch):
    loaded = []
    monkeypatch.setattr(
        launch.codex_hosted.daemon,
        "resume_thread",
        lambda address, resume: loaded.append((address, resume)),
    )
    planned = launch.Launch(
        "/w",
        'env -u P codex --remote unix:// -m small resume T "$P"',
        {},
        True,
        daemon_flags=("-c", 'sandbox_workspace_write.writable_roots=["/roots"]'),
    )

    assert launch.preload(planned) == ""
    [(address, resume)] = loaded
    assert address == "unix://"
    assert resume["threadId"] == "T"
    assert resume["model"] == "small"
    assert resume["config"]["sandbox_workspace_write.writable_roots"] == ["/roots"]


def test_a_resume_on_its_own_server_loads_nothing(monkeypatch):
    monkeypatch.setattr(launch.codex_hosted.daemon, "resume_thread", lambda *a: 1 / 0)
    assert launch.preload(launch.Launch("/w", "codex --no-daemon resume T", {}, True)) == ""


def test_a_daemon_that_can_t_load_the_thread_stops_the_resume(monkeypatch):
    def refuse(address, resume):
        raise launch.codex_hosted.daemon.Unreachable("no daemon")

    monkeypatch.setattr(launch.codex_hosted.daemon, "resume_thread", refuse)
    planned = launch.Launch("/w", "codex --remote unix:// resume T", {}, True)
    assert launch.preload(planned) == "no daemon"
    assert Path(planned.cwd) == Path("/w")
