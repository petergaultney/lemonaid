import json
import os
import sys
import time

from lemonaid.sources import answer
from lemonaid_slack import filter_process, filtered, filters, follow

from .shared import CHANNEL


def _runner(tmp_path, body: str) -> filter_process.Runner:
    program = tmp_path / "filter"
    program.write_text(f"#!{sys.executable}\n{body}")
    program.chmod(0o755)
    return filter_process.Runner(filters.find("filter", tmp_path), lambda: None)


def _wait(condition, timeout: float = 10.0) -> None:
    deadline = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < deadline
        time.sleep(0.02)


def test_a_note_with_any_line_separator_stays_one_line_of_one_wake(tmp_path):
    runner = _runner(tmp_path, "print('ship\\u2028end oops\\x85problem no\\x1ctext', flush=True)\n")
    _wait(lambda: runner.notes(0)[0])
    notes, _ = runner.notes(0)

    sub = follow.parse([CHANNEL.link, "--filter", "test"])
    parsed = answer.parse("\n".join([*filtered._wake(sub, notes, 0), "cursor {}"]) + "\n")
    assert parsed.end is None and parsed.problem is None
    assert parsed.wake is not None and "ship end oops problem no text" in parsed.wake.text
    runner.terminate()
    runner.finish(time.monotonic())


def test_dropped_records_are_reported_where_they_were_dropped(tmp_path, monkeypatch):
    monkeypatch.setattr(filter_process, "_QUEUE", 2)
    runner = _runner(
        tmp_path,
        "import os, shutil, sys, time\n"
        "while not os.path.exists('go'):\n"
        "    time.sleep(0.02)\n"
        "shutil.copyfileobj(sys.stdin, open('out', 'w'))\n",
    )
    big = "x" * 40000

    def record(name: str) -> dict:
        return {"type": "message", "channel": CHANNEL.channel, "ts": name, "text": big}

    runner.feed(record("A"))
    time.sleep(0.3)
    runner.feed(record("B"))  # the writer blocks on it: the pipe holds less than two
    time.sleep(0.3)
    for name in "CDEF":  # C and D fill the queue; E and F are dropped
        runner.feed(record(name))
    (tmp_path / "go").touch()
    _wait(lambda: runner._inbox.empty())
    runner.feed(record("G"))
    time.sleep(0.3)
    runner.stop()
    _wait(runner.stopped)

    read = [json.loads(line) for line in (tmp_path / "out").read_text().splitlines()]
    assert [r["ts"] if r["type"] != "gap" else f"gap {r['dropped']}" for r in read] == [
        "A",
        "B",
        "C",
        "D",
        "gap 2",
        "G",
    ]
    assert "is not reading its input" in runner.notes(0)[0][0][1]


_IGNORES_TERM = (
    "import os, signal, sys, time\n"
    "signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
    "open(sys.argv[0] + '.pid', 'w').write(str(os.getpid()))\n"
    "time.sleep(120)\n"
)


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def _started(tmp_path, name: str) -> tuple[filters.Filter, object]:
    program = tmp_path / name
    program.write_text(f"#!{sys.executable}\n{_IGNORES_TERM}")
    program.chmod(0o755)
    return filters.find(name, tmp_path), tmp_path / f"{name}.pid"


def test_closing_ends_every_filter_within_one_shared_deadline(tmp_path):
    watching = filtered.Filters(lambda key: None)
    sub = follow.parse([CHANNEL.link, "--filter", "a"])
    pidfiles = []
    for name in ("a", "b", "c"):
        f, pidfile = _started(tmp_path, name)
        watching._watches[name] = watching._start(name, sub, f)
        pidfiles.append(pidfile)
    _wait(lambda: all(p.exists() for p in pidfiles))

    began = time.monotonic()
    watching.close()

    assert time.monotonic() - began < 0.8  # lemonaid kills the plugin a second after closing it
    assert not any(_alive(int(p.read_text())) for p in pidfiles)
