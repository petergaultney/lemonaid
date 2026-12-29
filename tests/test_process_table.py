"""Every process from one `ps -A`, with terminals named as `ps -t` names them."""

import shutil
import subprocess
import sys
import time

import pytest

from lemonaid import process_table


def _ps(monkeypatch, out: str, returncode: int = 0) -> list[list[str]]:
    """The listings asked for, each with the time zone it asked `ps` to write in."""
    asked: list[list[str]] = []

    def run(argv, **kw):
        asked.append([*argv, f"TZ={kw['env']['TZ']}"])
        return subprocess.CompletedProcess(argv, returncode, out, "ps: boom")

    monkeypatch.setattr(subprocess, "run", run)
    return asked


def _ps_terminals() -> dict[tuple[str, str], str]:
    out = subprocess.run(
        ["ps", "-A", "-o", "pid=,tty=,lstart="],
        capture_output=True,
        text=True,
        env=process_table.in_utc(),
    )
    return {
        (pid, process_table.start_stamp(" ".join(start.split()))): tty
        for pid, tty, start in (
            line.split(None, 2) for line in out.stdout.splitlines() if line.strip()
        )
    }


@pytest.mark.skipif(sys.platform != "darwin", reason="ps -o tdev is macOS's")
def test_terminals_are_named_as_ps_names_them():
    """Compared only for processes whose terminal stayed put: a test's pty can close meanwhile."""
    before = _ps_terminals()
    named = {
        (pid, start): tty
        for pid, tty, start in process_table.listing("pid", "tty", "lstart", timeout=5)
    }
    after = _ps_terminals()
    steady = {process: tty for process, tty in before.items() if after.get(process) == tty}
    both = named.keys() & steady.keys()

    assert both
    assert {p: named[p] for p in both} == {p: steady[p] for p in both}


def test_a_column_of_several_words_stays_one_column(monkeypatch):
    monkeypatch.setattr(process_table.sys, "platform", "linux")
    asked = _ps(monkeypatch, "11  pts/3 Mon Nov 16 18:27:18 2026 codex resume abc\n12 ? \n")

    assert process_table.listing("pid", "tty", "lstart", "args", timeout=1) == [
        ["11", "pts/3", "1794853638", "codex resume abc"]
    ]
    assert asked == [["ps", "-A", "-ww", "-o", "pid=,tty=,lstart=,args=", "TZ=UTC0"]]


def test_a_failed_ps_raises(monkeypatch):
    _ps(monkeypatch, "", returncode=1)

    with pytest.raises(subprocess.CalledProcessError):
        process_table.listing("tty", "args", timeout=1)


def test_a_sandboxed_process_does_not_try_ps(monkeypatch):
    monkeypatch.setattr(process_table, "sandboxed", lambda: True)
    asked = _ps(monkeypatch, "11 ttys001\n")

    with pytest.raises(PermissionError):
        process_table.listing("pid", "tty", timeout=1)
    assert asked == []


@pytest.mark.skipif(not shutil.which("sandbox-exec"), reason="macOS sandboxes only")
def test_a_process_knows_when_it_runs_in_a_sandbox():
    code = "from lemonaid import process_table; print(process_table.sandboxed())"
    outside = [sys.executable, "-c", code]
    inside = ["sandbox-exec", "-p", "(version 1)(allow default)", *outside]

    assert subprocess.run(outside, capture_output=True, text=True).stdout.split() == ["False"]
    assert subprocess.run(inside, capture_output=True, text=True).stdout.split() == ["True"]


@pytest.mark.skipif(not shutil.which("sandbox-exec"), reason="macOS sandboxes only")
def test_another_process_s_sandbox_shows_from_outside():
    code = "print(flush=True); input()"
    python = [sys.executable, "-c", code]
    for argv, sandboxed in (
        (python, False),
        (["sandbox-exec", "-p", "(version 1)(allow default)", *python], True),
    ):
        with subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as process:
            process.stdout.readline()
            assert process_table.in_sandbox(process.pid) is sandboxed
            process.communicate(b"\n")


def test_a_start_read_now_is_the_same_start_only_to_the_second():
    assert process_table.same_start("1763317638", "1763317638")
    assert not process_table.same_start("1763317638", str(1763317638 + 900))
    assert not process_table.same_start("reused", "1763317638")


def test_a_start_recorded_in_local_time_matches_in_either_repeated_hour(monkeypatch):
    monkeypatch.setenv("TZ", "America/New_York")
    time.tzset()
    try:
        first, second = 1793512800 - 3600, 1793512800  # 01:00 EDT, then 01:00 EST on Nov 1
        for found in (first, second):
            legacy = time.strftime("%a %b %d %H:%M:%S %Y", time.localtime(found))
            assert process_table.same_start(legacy, str(found))
    finally:
        monkeypatch.undo()
        time.tzset()


def test_a_start_recorded_in_local_time_matches_while_the_zone_is_unchanged():
    legacy = time.strftime("%a %b %d %H:%M:%S %Y", time.localtime(1763317638))

    assert process_table.same_start(legacy, "1763317638")
    assert not process_table.same_start(legacy, str(1763317638 + 900))
