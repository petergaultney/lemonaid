"""Threads asking about recorded Codex processes share a scan, and never an old answer."""

import os
import threading
from concurrent import futures

from lemonaid.harness.codex import process_records
from lemonaid.launch.restart import state

_WRITTEN = 1_800_000_000


def _record(thread: str, pid: int) -> None:
    """Each record, and the folder, carry one fixed time, as on a filesystem whose clock is coarse."""
    identity = {"pid": pid, "parent": 1, "tty": "ttys001", "started": "1", "executable": "codex"}
    name = f"native-{thread}.json"
    state.write(name, {"session_id": thread, "identity": identity})
    for path in (state.root() / name, state.root()):
        os.utime(path, (_WRITTEN, _WRITTEN))


def _pids() -> dict[str, int]:
    return {r.thread: r.identity.pid for r in process_records.since(0)}


def test_callers_that_ask_during_a_scan_share_the_next_one(monkeypatch):
    _record("ada", 11)
    scanning, finish = threading.Event(), threading.Event()
    asked = threading.Semaphore(0)
    scans = []
    files, root = process_records._files, state.root

    def scan(folder):
        scans.append(folder)
        scanning.set()
        assert finish.wait(5)
        return files(folder)

    def counted_root():
        asked.release()
        return root()

    monkeypatch.setattr(process_records, "_files", scan)
    with futures.ThreadPoolExecutor(21) as pool:
        first = pool.submit(_pids)
        assert scanning.wait(5)
        monkeypatch.setattr(state, "root", counted_root)
        others = [pool.submit(_pids) for _ in range(20)]
        for _ in others:
            assert asked.acquire(timeout=5)
        _record("grace", 21)  # after the first scan began, before the others' scan does
        finish.set()

    assert first.result()["ada"] == 11
    assert [each.result() for each in others] == [{"ada": 11, "grace": 21}] * 20
    assert len(scans) < 10  # usually 2; a caller may ask just after the second one begins


def test_a_replaced_and_an_added_record_are_seen_though_no_time_changed():
    _record("ada", 11)
    assert _pids() == {"ada": 11}

    _record("ada", 12)
    assert _pids() == {"ada": 12}

    _record("grace", 21)
    assert _pids() == {"ada": 12, "grace": 21}


def test_an_unreadable_record_hides_no_other():
    _record("ada", 11)
    (state.root() / "native-broken.json").write_text("{")
    assert _pids() == {"ada": 11}


def test_no_folder_is_no_records():
    assert process_records.since(0) == []
