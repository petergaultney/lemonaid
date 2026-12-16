import datetime
from pathlib import Path

import pytest

from lemonaid.brief import store
from lemonaid.front_end.tmux.bootstrap import pair, starting
from lemonaid.inbox import db

_TODAY = datetime.date(2026, 12, 16)


@pytest.fixture
def briefs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(store, "briefs_dir", lambda: tmp_path)
    return tmp_path


def test_hq_has_no_parent_and_setup_is_its_child(briefs: Path) -> None:
    with db.connect() as conn:
        hq = starting.write_brief(conn, pair.HQ, _TODAY, "")
        hq_id = starting.identity.from_path(hq)
        setup = starting.write_brief(conn, pair.SETUP, _TODAY, hq_id)

    assert "parent:" not in hq.read_text().lower().split("## now")[0]
    assert f"parent: {hq_id}" in setup.read_text()
    assert pair.SETUP.goal in setup.read_text()


def test_a_brief_no_lemon_took_up_is_found_and_can_be_started(briefs: Path) -> None:
    with db.connect() as conn:
        assert starting.find(conn, pair.HQ) is None
        path = starting.write_brief(conn, pair.HQ, _TODAY, "")
        found = starting.find(conn, pair.HQ)

    assert found is not None
    assert found.brief == path.resolve()
    assert not found.running
    assert not found.silent_window
    assert starting.startable(found)


def test_a_session_name_in_use_gets_a_number(monkeypatch: pytest.MonkeyPatch) -> None:
    class Listed:
        stdout = "HQ\nHQ-2\nwork\n"

    monkeypatch.setattr(starting.tmux, "run", lambda args: Listed())

    assert starting._free_session("HQ") == "HQ-3"
    assert starting._free_session("setup") == "setup"
