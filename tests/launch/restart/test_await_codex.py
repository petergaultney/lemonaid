from lemonaid.launch.restart import coordinator, pane, process


def _pane() -> pane.Pane:
    return pane.Pane(
        socket="",
        pane="%1",
        window="@1",
        tty="/dev/ttys900",
        pid=1,
        dead=False,
        cwd="/tmp",
    )


def _identity(executable: str) -> process.Identity:
    return process.Identity(pid=2, parent=1, tty="/dev/ttys900", started="0", executable=executable)


def test_await_codex_returns_once_codex_runs_on_the_terminal(monkeypatch) -> None:
    monkeypatch.setattr(
        coordinator.process,
        "on_tty",
        lambda tty: [_identity("/bin/fish"), _identity("/opt/codex/bin/codex")],
    )

    coordinator._await_codex(_pane())
