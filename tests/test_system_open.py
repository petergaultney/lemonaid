import subprocess
import time

import pytest

from lemonaid import handlers, system_open


@pytest.fixture
def opener(monkeypatch, tmp_path):
    """Makes the system's opener a shell script."""

    def write(script: str) -> None:
        path = tmp_path / "opener"
        path.write_text(f"#!/bin/sh\n{script}\n")
        path.chmod(0o755)
        monkeypatch.setattr(system_open, "_OPENER", str(path))

    return write


def test_a_machine_with_no_opener_is_reported_rather_than_raised(monkeypatch, caplog):
    monkeypatch.setattr(system_open, "_OPENER", "lemonaid-has-no-such-opener")

    with caplog.at_level("WARNING"):
        system_open.start("https://example.com")
        assert not system_open.succeeded("https://example.com")
        assert not handlers.handle_notification({"open_uri": "https://example.com"})

    assert caplog.text.count("could not open https://example.com") == 3


@pytest.mark.parametrize(("code", "opened"), [(0, True), (3, False)])
def test_the_openers_exit_says_whether_it_opened(opener, tmp_path, code, opened):
    opener(f'echo "$1" > {tmp_path}/target; exit {code}')

    assert system_open.succeeded("/notes/a b.md") is opened
    assert (tmp_path / "target").read_text() == "/notes/a b.md\n"


def test_a_caller_that_can_wait_hears_a_late_refusal(opener):
    opener("sleep 0.3; exit 4")

    assert system_open.succeeded("/notes/a.md", within=0.05)
    assert not system_open.succeeded("/notes/a.md")


def test_an_opener_that_lasts_as_long_as_the_app_is_not_waited_for(opener, monkeypatch):
    monkeypatch.setattr(handlers, "_OPENER_SECONDS", 0.1)
    started, popen = [], subprocess.Popen
    monkeypatch.setattr(
        subprocess, "Popen", lambda *a, **kw: started.append(popen(*a, **kw)) or started[-1]
    )
    opener("exec sleep 30")

    before = time.monotonic()
    try:
        assert handlers.handle_notification({"open_uri": "file:///notes/a.md"})
        assert time.monotonic() - before < 10
        assert started[0].poll() is None, "the app was stopped"
    finally:
        started[0].kill()
        started[0].wait()
