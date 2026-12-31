import os
import shutil
import tempfile
import types
from pathlib import Path

# Set before lemonaid is imported, since its log handler opens the file at import.
_LAST_RESORT = Path(tempfile.mkdtemp(prefix="lemonaid-tests-"))
os.environ["LEMONAID_LOG"] = str(_LAST_RESORT / "lemonaid.log")

import pytest  # noqa: E402

from lemonaid import dev_sandbox  # noqa: E402
from lemonaid.harness import command_environment  # noqa: E402
from lemonaid.harness.claude import notify, print_mode, session_socket  # noqa: E402
from lemonaid.harness.codex import app_server as codex_app_server  # noqa: E402
from lemonaid.harness.codex import invocation as codex_invocation  # noqa: E402
from lemonaid.harness.codex import processes as codex_processes  # noqa: E402
from lemonaid.harness.codex import queued as codex_queued  # noqa: E402
from lemonaid.harness.codex import threads as codex_threads  # noqa: E402
from lemonaid.hooks import end_reports  # noqa: E402
from lemonaid.inbox import db, presence  # noqa: E402
from lemonaid.inbox.tui import app as tui_app  # noqa: E402
from lemonaid.inbox.tui.views import usage_view  # noqa: E402
from lemonaid.lemon_watchers import watcher  # noqa: E402
from lemonaid.messages import service  # noqa: E402
from lemonaid.watch import pr_poller, restart, scout_start  # noqa: E402
from lemonaid_slack import api as slack_api  # noqa: E402
from lemonaid_slack import session as slack_session  # noqa: E402
from lemonaid_slack import session_linux as slack_session_linux  # noqa: E402
from tests import codex_fakes, tmux_guard  # noqa: E402

# The per-test fixtures below are monkeypatches, and `monkeypatch.undo()` in a test
# reverts them all, which once pointed a test's migration at the live database and
# the real homes. These process-wide defaults are what an undone test falls back to.
for _name, _path in (
    ("LEMONAID_DB", "lemonaid.db"),
    ("LEMONAID_CONFIG", "config.toml"),
    ("LEMONAID_STATE_DIR", "state"),
    ("LEMONAID_BRIEFS_DIR", "briefs"),
    ("LEMONAID_LEMONS_DIR", "lemons"),
    ("LEMONAID_LEGACY_BRIEFS_DIR", "brief-lemons"),
    ("LEMONAID_CLAUDE_SKILLS_DIR", "claude/skills"),
    ("LEMONAID_CODEX_SKILLS_DIR", "codex/skills"),
):
    os.environ[_name] = str(_LAST_RESORT / _path)
# pytest-xdist workers inherit the TMUX and PATH set below, so the first process records
# the real TMUX and tmux.
_DEVELOPER_TMUX = os.environ.setdefault("LEMONAID_TESTS_DEVELOPER_TMUX", os.environ.get("TMUX", ""))
_TMUX_GUARD = tmux_guard.install(
    _LAST_RESORT / "tmux-guard",
    os.environ.setdefault("LEMONAID_TESTS_REAL_TMUX", shutil.which("tmux") or ""),
    tmux_guard.guarded(_DEVELOPER_TMUX, os.environ.get("TMUX_TMPDIR", "")),
)
if _TMUX_GUARD:
    os.environ["PATH"] = f"{_TMUX_GUARD.bin}{os.pathsep}{os.environ['PATH']}"
os.environ["TMUX"] = "/nonexistent/lemonaid-tests,0,0"
# The Slack plugin, run as its own process by a test, finds this `security` before the real one,
# so it can never read the developer's Keychain.
_NO_KEYCHAIN = _LAST_RESORT / "no-keychain"
_NO_KEYCHAIN.mkdir(exist_ok=True)
(_NO_KEYCHAIN / "security").write_text(
    "#!/bin/sh\necho 'tests never use the Keychain' >&2\nexit 1\n"
)
(_NO_KEYCHAIN / "security").chmod(0o755)
os.environ["PATH"] = f"{_NO_KEYCHAIN}{os.pathsep}{os.environ['PATH']}"
os.environ[codex_app_server.NO_APP_SERVER] = "1"  # also for lemonaid run as a subprocess
os.environ[scout_start.NO_HOST] = "1"  # a host would outlive the test, running its watcher
os.environ.pop(dev_sandbox.ROOT, None)  # set in a pane of `scripts/sandbox`, it refuses deliveries


@pytest.fixture(autouse=True)
def _no_latest_usage(monkeypatch):
    monkeypatch.setattr(usage_view, "_latest", None)


@pytest.fixture(autouse=True)
def _off_the_developers_tmux():
    """Fail a test whose tmux command tests/tmux_guard.py refused."""
    yield

    if _TMUX_GUARD and (refused := tmux_guard.take(_TMUX_GUARD)):
        pytest.fail(f"ran tmux against the developer's own server:\n{refused}")


@pytest.fixture(autouse=True)
def _not_under_codex(monkeypatch):
    """Hooks under test must not see whatever `codex` is running the suite."""
    monkeypatch.setattr(codex_invocation, "command", lambda: [])


@pytest.fixture(autouse=True)
def _not_in_a_harness_s_sandbox(monkeypatch):
    """Tests may start servers of their own from whatever sandbox runs the suite."""
    monkeypatch.setattr(command_environment, "refusal", lambda env, what: "")


@pytest.fixture(autouse=True)
def _not_a_print_session(monkeypatch):
    """Hooks under test must register whatever `claude -p` is running the suite."""
    monkeypatch.setattr(
        notify,
        "print_mode",
        types.SimpleNamespace(is_print_session=lambda: False, PrintSession=print_mode.PrintSession),
    )


@pytest.fixture(scope="session", autouse=True)
def _private_tmux_directory():
    # kill-server leaves its socket behind. Keep named test servers out of the
    # user's socket directory, with a short path for Unix socket length limits.
    previous = os.environ.get("TMUX_TMPDIR")
    with tempfile.TemporaryDirectory(prefix="lma-tmux-", dir="/tmp") as directory:
        os.environ["TMUX_TMPDIR"] = directory
        try:
            yield
        finally:
            if previous is None:
                os.environ.pop("TMUX_TMPDIR", None)
            else:
                os.environ["TMUX_TMPDIR"] = previous


@pytest.fixture(autouse=True)
def _no_real_tmux(monkeypatch):
    """Point every un-stubbed `tmux` call at a socket that does not exist.

    Setters in front_end/tmux/scratch.py mirror state into tmux options, so a test that
    only meant to exercise a file write would otherwise set options on the
    developer's own server. Tests that want a server start their own and
    override this.
    """
    monkeypatch.setenv("TMUX", "/nonexistent/lemonaid-tests,0,0")


@pytest.fixture(autouse=True)
def _no_live_codex_threads(monkeypatch):
    monkeypatch.setattr(codex_processes, "thread_ttys", lambda: None)
    monkeypatch.setattr(codex_processes, "open_threads", lambda max_age=0.0: None)
    monkeypatch.setattr(codex_processes, "owner", lambda thread, max_age=0.0: None)


@pytest.fixture(autouse=True)
def _no_shared_codex_listing(monkeypatch):
    """Each test lists Codex processes afresh rather than reusing another test's listing."""
    monkeypatch.setattr(codex_processes, "_latest", codex_processes._Answer(float("-inf"), None, 0))


@pytest.fixture(autouse=True)
def codex_records(monkeypatch) -> codex_fakes.Records:
    """What a test's Codex has stored: a record, or None for a thread it has no conversation
    for. A thread left out is one Codex can't be asked about.

    tests/test_codex_threads.py keeps the real `_ask` from import time.
    """
    records = codex_fakes.Records()
    monkeypatch.setattr(codex_threads, "_ask", records.answers)
    monkeypatch.setattr(
        codex_threads,
        "latest_in",
        lambda cwd: max(
            (r for r in records.values() if r and r.cwd == cwd and not r.parent),
            key=lambda r: r.updated_at,
            default=None,
        ),
    )
    return records


@pytest.fixture(autouse=True)
def _no_live_codex_queue(monkeypatch):
    """The developer's own Codex queue holds no messages for a test's lemons.

    tests/test_codex_queued.py keeps the real `held` from import time.
    """
    monkeypatch.setattr(codex_queued, "held", lambda home: {})


@pytest.fixture(autouse=True)
def _no_harness_end_reports(monkeypatch):
    """No harness reports its quits, whatever the developer's own Claude and Codex settings.

    tests/hooks/test_end_reports.py keeps the real `reported` from import time.
    """
    monkeypatch.setattr(end_reports, "reported", lambda harness, cwd: False)


class _NoLoopWatchdog:
    def __init__(self, threshold: float) -> None: ...
    def start(self) -> None: ...
    def stop(self) -> None: ...
    def worst(self, now: float) -> float:
        return 0.0


@pytest.fixture(autouse=True)
def _no_loop_watchdog(monkeypatch):
    """The watchdog's thread walks the loop thread's frames, which segfaulted CPython 3.11 under load.

    tests/inbox/tui/test_loop_watchdog.py builds the real `Watchdog` itself.
    """
    monkeypatch.setattr(tui_app, "loop_watchdog", types.SimpleNamespace(Watchdog=_NoLoopWatchdog))


@pytest.fixture(autouse=True)
def _no_claude_binary(monkeypatch):
    """The inbox finds no Claude Code to check for lemonaid's patch, whatever is installed.

    The check runs in a worker and refreshes the inbox when it finishes, which fails a test that
    forbids refreshes and hangs one that holds the database locked.
    tests/inbox/tui/test_claude_patch_check.py gives the inbox a binary of its own.
    """
    monkeypatch.setattr(tui_app, "find_binary", lambda: None)


@pytest.fixture(autouse=True)
def _no_presence_marks(monkeypatch):
    """No card is marked `deaf` or `dead` from the host's processes and waiter locks.

    tests/test_presence.py keeps the real `Probe.marks` from import time.
    """
    monkeypatch.setattr(presence.Probe, "marks", lambda self, rows, lemon_ids, now: {})


@pytest.fixture(autouse=True)
def _no_harness_identity(monkeypatch):
    """`--self` reads these first, and a test run from inside a lemon inherits its own."""
    for name in ("LEMONAID_CHANNEL", "CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "TMUX_PANE"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture(autouse=True)
def _own_database(monkeypatch, tmp_path):
    """Every test gets an empty inbox of its own.

    Constructing a LemonaidApp starts its watcher, and a watcher reading the
    real inbox archived four live sessions the moment the tmux it could see was
    a test server with none of their ttys. It also made layout tests depend on
    whatever happened to be in the inbox at the time.
    """
    monkeypatch.setattr(db, "get_db_path", lambda: tmp_path / "lemonaid.db")


@pytest.fixture(autouse=True)
def _own_state_and_config(monkeypatch, tmp_path):
    """Scratch-pane and back-location state, the config, and briefs stay out of $HOME."""
    monkeypatch.setenv("LEMONAID_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("LEMONAID_BRIEFS_DIR", str(tmp_path / "briefs"))
    monkeypatch.delenv("LEMONAID_MESSAGES_DIR", raising=False)
    monkeypatch.setenv("LEMONAID_CONFIG", str(tmp_path / "config.toml"))


@pytest.fixture(autouse=True)
def _own_skill_dirs(monkeypatch, tmp_path):
    """`skills install` links into each harness's skills directory, never the real ones."""
    monkeypatch.setenv("LEMONAID_CLAUDE_SKILLS_DIR", str(tmp_path / "claude" / "skills"))
    monkeypatch.setenv("LEMONAID_CODEX_SKILLS_DIR", str(tmp_path / "codex" / "skills"))


@pytest.fixture(autouse=True)
def _own_watch_state(monkeypatch, tmp_path_factory):
    """Doc waiters' locks, reported threads, and watch lists are shared with live waiters.

    Deleting a live waiter's lock breaks its duplicate detection until it restarts, so
    `$TMPDIR/watch-doc` and the OpenClaw watch lists both move to the test's own
    directories, outside `tmp_path` so tests that list it see only their own files.
    """
    monkeypatch.setenv("TMPDIR", str(tmp_path_factory.mktemp("tmpdir")))
    monkeypatch.setattr(tempfile, "tempdir", None)
    monkeypatch.setenv("LEMONAID_WATCH_LISTS_DIR", str(tmp_path_factory.mktemp("watch-lists")))


@pytest.fixture(autouse=True)
def _no_detached_delivery_service(monkeypatch):
    """A spawned service outlives the test, and its database is the real one.

    The database override above patches a function, which a child process
    never sees. Tests of starting the service stub `subprocess.Popen` instead.
    """
    monkeypatch.setattr(service, "ensure_running", lambda: None)


@pytest.fixture(autouse=True)
def _no_background_pr_poller(monkeypatch):
    """The poller thread outlives the test that starts it, and every minute it runs a cycle
    inside whichever test is running then, with that test's state and its stubs of GitHub."""
    monkeypatch.setattr(pr_poller, "ensure_running", lambda: None)


@pytest.fixture(autouse=True)
def _no_reexec(monkeypatch):
    """A scout host under test must never replace the test process with a new lemonaid.

    A restart request that an earlier test's signal left behind would otherwise end the
    next host at once and re-exec the pytest worker.
    """

    def refuse() -> None:
        raise AssertionError("a test tried to re-exec its process into lemonaid")

    monkeypatch.setattr(restart, "restart", refuse)
    monkeypatch.setattr(restart, "_requested", False)


@pytest.fixture(autouse=True)
def _no_detached_push_scout(monkeypatch, tmp_path):
    """A spawned scout host outlives the test and reads the real database, as the service would.

    Claude's own session list and settings move to the test's directory too.
    """
    monkeypatch.setattr(session_socket, "claude_dir", lambda: tmp_path / "claude-home")
    monkeypatch.setattr(scout_start, "_spawn", lambda: None)


@pytest.fixture(autouse=True)
def _watchers_must_not_outlive_tests(_no_real_tmux, _own_database):
    """Fail safely if a test leaves the DB-mutating watcher behind.

    The cleanup runs before the database and TMUX monkeypatches are undone. A
    leaked watcher must never get a chance to observe the developer's real
    inbox while it still carries a test's fake view of tmux.
    """
    yield

    thread = watcher._watcher_thread
    if thread is not None and thread.is_alive():
        watcher.stop_unified_watcher()
        pytest.fail("test leaked the unified watcher thread")


def _offline(*args, **kwargs):
    raise AssertionError("a test reached the real Keychain or Slack; stub it")


@pytest.fixture(autouse=True)
def _no_real_slack(monkeypatch):
    """No test reads the user's Slack session from the Keychain, or calls Slack with it.

    Tests of either stub `session._run` or `api._open` themselves (tests/slack/shared.py).
    """
    monkeypatch.setattr(slack_session, "_run", _offline)
    monkeypatch.setattr(slack_session, "_MAC", False)
    monkeypatch.setattr(
        slack_session_linux,
        "keyring",
        types.SimpleNamespace(
            get_password=_offline, set_password=_offline, delete_password=_offline
        ),
    )
    monkeypatch.setattr(slack_api, "_open", _offline)
