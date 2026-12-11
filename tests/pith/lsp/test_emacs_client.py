"""The emacs client (`src/pith/lsp/emacs`), driven by ERT in `emacs --batch` against a real
`pith lsp` (`emacs/pith-test.el`). Skipped without emacs 30. The evil tests run when evil is
found: in `EMACS_EVIL_DIR`, else in `~/.emacs.d/elpa`; they are skipped otherwise."""

import contextlib
import glob
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import typing as ty
from pathlib import Path

import pytest

from pith.lsp import cli

_TESTS = Path(__file__).parent / "emacs" / "pith-test.el"
# The whole run, from starting emacs to the last test. Each test also has a limit of its own
# (`pith-test--with-work`), which ends a Lisp loop that lets emacs run timers (one that waits
# for output, as the tests' waits do), but not a loop that never yields or one in emacs's C code.
_RUN_SECONDS: ty.Final = float(os.environ.get("PITH_EMACS_RUN_SECONDS", "300"))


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
        emacs = _run_to_the_end(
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
        )

    output = emacs.stdout[-4000:] + emacs.stderr[-60000:]
    assert emacs.returncode == 0, output
    # ERT exits 0 when a test quits or is aborted, counting it neither way
    ran = re.search(
        r"^Ran (\d+) tests?, (\d+) results? as expected(?:.*?, (\d+) skipped)?", output, re.M
    )
    assert ran is not None, output
    assert int(ran[1]) == int(ran[2]) + int(ran[3] or 0), output


def _run_to_the_end(
    command: list[str], *, cwd: Path, env: dict[str, str]
) -> subprocess.CompletedProcess[str]:
    """Run emacs in a process group of its own, and kill the whole group when the run takes
    longer than `_RUN_SECONDS` or the test stops early. The `emacs` on PATH can be a shell
    script that starts emacs as its child, so killing the process we started would leave emacs
    running, and a hang would spin on with no parent."""
    process = subprocess.Popen(
        command,
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    try:
        stdout, stderr = process.communicate(timeout=_RUN_SECONDS)
    except subprocess.TimeoutExpired:
        _kill_group(process)
        stdout, stderr = process.communicate()
        pytest.fail(f"emacs ran past {_RUN_SECONDS:.0f} s and was killed\n{stderr[-6000:]}")
    finally:
        # on every way out: the launcher may have exited while emacs, its child, runs on
        _kill_group(process)
    return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)


def _kill_group(process: subprocess.Popen[str]) -> None:
    with contextlib.suppress(ProcessLookupError):
        os.killpg(process.pid, signal.SIGKILL)
    process.wait()


def _gone(pid: int) -> bool:
    """Whether process *pid* has ended, waiting a little for it to."""
    for _ in range(100):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.02)
    return False


def test_a_run_leaves_no_child_behind_when_its_launcher_exits_first(tmp_path) -> None:
    child_pid = tmp_path / "child.pid"
    launcher = "sleep 60 >/dev/null 2>&1 & echo $! > child.pid"  # cwd is tmp_path

    _run_to_the_end(["sh", "-c", launcher], cwd=tmp_path, env=dict(os.environ))

    assert _gone(int(child_pid.read_text()))


def test_a_run_that_stops_early_leaves_no_child_behind(tmp_path, monkeypatch) -> None:
    child_pid = tmp_path / "child.pid"
    launcher = "sleep 60 >/dev/null 2>&1 & echo $! > child.pid"  # cwd is tmp_path

    def interrupted(self, *_, **__):
        self.wait(timeout=10)  # the launcher has exited, leaving its child running
        raise KeyboardInterrupt

    monkeypatch.setattr(subprocess.Popen, "communicate", interrupted)
    with pytest.raises(KeyboardInterrupt):
        _run_to_the_end(["sh", "-c", launcher], cwd=tmp_path, env=dict(os.environ))

    assert _gone(int(child_pid.read_text()))
