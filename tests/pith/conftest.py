import json
import os
import pathlib
import stat
import sys

import pytest

_FAKE: pathlib.Path = pathlib.Path(__file__).parent / "fake_lemonaid.py"


@pytest.fixture(autouse=True)
def _pith_state_and_a_fake_lemonaid(tmp_path, monkeypatch) -> None:
    """pith's state in the test's directory, and a fake `lemonaid` for the commands it calls,
    so no test reads or writes a real inbox."""
    command = tmp_path / "fake-lemonaid"
    command.write_text(
        f"#!{sys.executable}\nimport runpy\nrunpy.run_path({str(_FAKE)!r}, run_name='__main__')\n"
    )
    command.chmod(command.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PITH_STATE_DIR", str(tmp_path / "pith-state"))
    monkeypatch.setenv("PITH_LEMONAID", str(command))
    monkeypatch.setenv("FAKE_LEMONAID_STATE", str(tmp_path / "fake-inbox.json"))
    monkeypatch.delenv("FAKE_SIGNATURE", raising=False)
    monkeypatch.delenv("FAKE_CHANNEL", raising=False)


def inbox_rows() -> dict:
    """The fake inbox's rows by channel."""
    path = pathlib.Path(os.environ["FAKE_LEMONAID_STATE"])
    return json.loads(path.read_text()) if path.exists() else {}
