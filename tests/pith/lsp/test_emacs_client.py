"""The emacs client (`src/pith/lsp/emacs`), driven by ERT in `emacs --batch` against a real
`pith lsp` (`emacs/pith-test.el`). Skipped without emacs 30. The evil tests run when evil is
found: in `EMACS_EVIL_DIR`, else in `~/.emacs.d/elpa`; they are skipped otherwise."""

import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from pith.lsp import cli

_TESTS = Path(__file__).parent / "emacs" / "pith-test.el"


def _emacs_30() -> bool:
    emacs = shutil.which("emacs")
    if emacs is None:
        return False
    version = subprocess.run([emacs, "--version"], capture_output=True, text=True).stdout
    found = re.match(r"GNU Emacs (\d+)", version)
    return found is not None and int(found[1]) >= 30


def _evil_load_path() -> list[str]:
    """evil's directory and goto-chg's beside it, when evil is installed."""
    if found := os.environ.get("EMACS_EVIL_DIR"):
        return [found]
    elpa = Path("~/.emacs.d/elpa").expanduser()
    return [
        sorted(glob.glob(str(elpa / pattern)))[-1]
        for pattern in ("evil-[0-9]*", "goto-chg-[0-9]*")
        if glob.glob(str(elpa / pattern))
    ]


@pytest.mark.skipif(not _emacs_30(), reason="needs emacs 30")
def test_the_emacs_client(tmp_path) -> None:
    (tmp_path / ".git").mkdir()
    config = tmp_path / "config.toml"
    config.write_text('[plugin.pith]\nauthor = "Caleb Gregory"\n')
    # a short state directory: the server's socket path must fit in 104 bytes
    with tempfile.TemporaryDirectory(prefix="lma-em-", dir="/tmp") as state:
        environ = {
            **os.environ,
            "PATH": f"{Path(sys.executable).parent}{os.pathsep}{os.environ['PATH']}",
            "WORK": str(tmp_path),
            "PITH_STATE_DIR": state,
            "LEMONAID_CONFIG": str(config),
            "FAKE_SIGNATURE": "BraveFig (Author)",  # a lemon's --self, through the fake lemonaid
            "FAKE_CHANNEL": "claude:brave",
        }
        for name in ("TMUX", "TMUX_PANE", "WEZTERM_PANE", "CMUX_SURFACE_ID", "EMACSLOADPATH"):
            environ.pop(name, None)
        load_path = [cli._EMACS_CLIENT, *_evil_load_path()]
        emacs = subprocess.run(
            [
                "emacs",
                "--batch",
                "-Q",
                *(argument for directory in load_path for argument in ("-L", str(directory))),
                "-l",
                str(_TESTS),
                "--eval",
                '(ert-run-tests-batch-and-exit (or (getenv "PITH_TESTS") t))',
            ],
            cwd=tmp_path,
            env=environ,
            capture_output=True,
            text=True,
            timeout=600,
        )

    output = emacs.stdout[-4000:] + emacs.stderr[-60000:]
    assert emacs.returncode == 0, output
    # ERT exits 0 when a test quits or is aborted, counting it neither way
    ran = re.search(r"^Ran (\d+) tests?, (\d+) results? as expected(?:.*?, (\d+) skipped)?", output, re.M)
    assert ran is not None, output
    assert int(ran[1]) == int(ran[2]) + int(ran[3] or 0), output
