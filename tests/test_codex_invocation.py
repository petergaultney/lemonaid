"""A Codex hook reads the command line of the `codex` process above it."""

import json
import subprocess
import sys

import pytest

from lemonaid import process_table
from lemonaid.harness.claude import launch_args
from lemonaid.harness.codex import invocation
from lemonaid.launch.restart import process

_COMMAND = invocation.command  # conftest stubs it for every test


@pytest.mark.skipif(process_table.sandboxed(), reason="the sandbox denies ps")
@pytest.mark.parametrize("name", ["codex", "codex-aarch64-apple-darwin"])
def test_a_hook_reads_the_argv_of_the_codex_above_it(tmp_path, name):
    """A real process tree: a `codex` (Python, through a link) runs a hook that asks. On
    Linux, `ps` cuts the release binary's name to `codex-aarch64-a`."""
    codex = tmp_path / name
    codex.symlink_to(sys.executable)
    hook = (
        "import json; from lemonaid.harness.codex import invocation; "
        "print(json.dumps(invocation.command()))"
    )
    argv = [
        str(codex),
        "-c",
        f"import subprocess; subprocess.run([{sys.executable!r}, '-c', {hook!r}], check=True)",
        "exec",
        "resume",
        "01a23f83-5f49-79d1-ba89-a530e74efd40",
    ]

    out = subprocess.run(argv, capture_output=True, text=True, check=True, timeout=60).stdout

    assert json.loads(out) == argv


@pytest.mark.parametrize(
    ("executable", "cli"),
    [
        ("/opt/homebrew/bin/codex", True),
        ("/usr/local/bin/codex-aarch64-apple-darwin", True),  # a release binary, not renamed
        ("codex-x86_64-un", True),  # Linux's `ps` cuts the name to 15 characters
        ("/usr/local/bin/codex-exec-server", False),  # a helper binary
        ("/bin/zsh", False),
    ],
)
def test_a_hook_reads_the_argv_of_the_codex_cli_only(monkeypatch, executable, cli):
    above = process.Identity(2, 1, "ttys001", "Mon Dec  7 09:00:00 2026", executable)
    monkeypatch.setattr(process, "ancestry", lambda pid: [above])
    monkeypatch.setattr(launch_args, "argv", lambda pid: [executable, "resume"])

    assert _COMMAND() == ([executable, "resume"] if cli else [])


def test_a_hook_that_cannot_run_ps_reads_no_command(monkeypatch):
    """A macOS sandbox, such as a Codex lemon's shell, denies the setuid `ps`."""

    def denied(*args, **kwargs):
        raise PermissionError(1, "Operation not permitted", "ps")

    monkeypatch.setattr(process.subprocess, "run", denied)

    assert _COMMAND() == []
