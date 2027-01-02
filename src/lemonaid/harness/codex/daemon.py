"""Codex's shared app-server daemon, which a lemon's terminal and the Codex app can both join.

A lemon hosted there runs its thread in the daemon, not in its terminal's process, so its
hooks run under the daemon and carry no pane of their own. lemonaid therefore creates
the thread itself and has the terminal resume it by ID (`launch/codex_hosted.py`); the
terminal's command line then names the thread it shows.

Nothing here stops or restarts the daemon: other lemons and the app share it.
"""

import contextlib
import json
import os
import shutil
import subprocess
import time
import typing as ty
from collections import abc
from pathlib import Path

from websockets import exceptions as websocket_errors
from websockets.sync import client as websocket_client

from ... import dev_sandbox
from ...log import get_logger
from .. import command_environment
from . import app_server, daemon_setup

_log = get_logger("codex.daemon")

_TIMEOUT = 15.0
_START_TIMEOUT = 30.0
_POLL_SECONDS = 5.0
SCHEME = "unix://"


class Unreachable(Exception):
    pass


class Refused(Unreachable):
    """The daemon answered the request with an error, so it did nothing."""


class Untrusted(Exception):
    pass


def socket_path(address: str) -> Path:
    """The socket a `--remote unix://[PATH]` address names; `unix://` alone is the default one."""
    path = address.removeprefix(SCHEME)
    return (
        Path(path).expanduser()
        if path
        else daemon_setup.codex_home() / "app-server-control" / "app-server-control.sock"
    )


def _start() -> None:
    """Start the daemon if it isn't running; Codex does nothing when it is.

    Every thread on it gets its environment, so it starts with no lemon's own.
    """
    codex = shutil.which("codex")
    if codex is None or os.environ.get(app_server.NO_APP_SERVER):
        raise Unreachable("the Codex daemon isn't running, and codex can't be run to start it")

    if why := command_environment.refusal(os.environ, "a Codex daemon"):
        raise Unreachable(f"the Codex daemon isn't running: {why}")

    try:
        subprocess.run(
            [codex, "app-server", "daemon", "start"],
            capture_output=True,
            text=True,
            check=True,
            timeout=_START_TIMEOUT,
            env=command_environment.for_background(os.environ),
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as error:
        raise Unreachable(f"could not start the Codex daemon: {error}") from error


class Connection:
    def __init__(self, socket: Path, experimental: bool = False) -> None:
        self._ws = websocket_client.unix_connect(str(socket), open_timeout=_TIMEOUT)
        self._ids = 0
        client = {"clientInfo": {"name": "lemonaid", "version": "0"}}
        capabilities = {"capabilities": {"experimentalApi": True}} if experimental else {}
        self.ask("initialize", {**client, **capabilities})
        self._ws.send(json.dumps({"method": "initialized"}))

    def ask(self, method: str, params: dict[str, ty.Any]) -> dict[str, ty.Any]:
        """The daemon's result; Refused when it answered with an error, Unreachable when the
        request may have been sent but no answer came."""
        self._ids += 1
        try:
            self._ws.send(json.dumps({"id": self._ids, "method": method, "params": params}))
            while True:  # notifications the daemon sends every client are skipped
                reply = json.loads(self._ws.recv(timeout=_TIMEOUT))
                if reply.get("id") == self._ids:
                    break
        except (OSError, TimeoutError, websocket_errors.WebSocketException) as error:
            raise Unreachable(f"{method}: the Codex daemon did not answer: {error}") from error

        if "error" in reply:
            raise Refused(f"{method}: {reply['error'].get('message', reply['error'])}")

        return reply["result"]

    def close(self) -> None:
        self._ws.close()


@contextlib.contextmanager
def connected(
    address: str, start: bool = True, experimental: bool = False
) -> abc.Iterator[Connection]:
    """A connection to the daemon at *address*, starting the daemon first if *start*.
    *experimental* asks for the requests Codex may still change, which it refuses otherwise.

    Raises Unreachable, or Refused when the daemon answers a request with an error.
    """
    socket = socket_path(address)
    if not socket.exists():
        if not start:
            raise Unreachable(f"the Codex daemon isn't running at {socket}")

        _start()

    try:
        connection = Connection(socket, experimental)
    except (OSError, TimeoutError, websocket_errors.WebSocketException) as error:
        raise Unreachable(f"could not reach the Codex daemon at {socket}: {error}") from error

    try:
        yield connection
    except (OSError, TimeoutError, KeyError, websocket_errors.WebSocketException) as error:
        raise Unreachable(f"the Codex daemon did not answer: {error}") from error
    finally:
        connection.close()


def _entry(connection: Connection, directory: str) -> dict[str, ty.Any] | None:
    """Codex's saved config entry for *directory* itself, by its real path or the one
    given; None when it has none. An entry for its repository doesn't count."""
    projects = connection.ask("config/read", {"cwd": directory})["config"].get("projects") or {}
    keys = (os.path.realpath(directory), directory)
    return next((projects[key] for key in keys if key in projects), None)


def _require_trust(connection: Connection, directory: str) -> None:
    """Raise Untrusted if Codex's saved config has an entry for *directory* itself that
    doesn't trust it.

    A folder without an entry of its own is Codex's to judge, by its repository; if a
    terminal then stops at the trust prompt, the startup-dialog check reports it.
    """
    entry = _entry(connection, directory)
    if entry is not None and entry.get("trust_level") != "trusted":
        raise Untrusted(
            f"Codex's config doesn't trust {directory}, so a lemon on its shared daemon would "
            "stop at Codex's folder-trust prompt. Trust the folder first: run `codex` there "
            "once and choose to trust it."
        )


_SANDBOX_KEYS = {"sandbox_mode", "default_permissions"}


def _writable(connection: Connection, start: dict[str, ty.Any]) -> dict[str, ty.Any]:
    """*start*, asking for the workspace-write sandbox when neither it (`sandbox`, or a
    `-c` override in its `config`) nor Codex's saved config chooses one.

    Codex saves a new thread's folder as trusted only when the thread may write to it,
    and without a saved entry its default is read-only, so a folder that inherits no
    trust (a worktree whose main checkout has no `.git`) would get none, and its
    terminal would stop at the trust prompt.
    """
    if "sandbox" in start or _SANDBOX_KEYS & set(start.get("config") or {}):
        return start

    config = connection.ask("config/read", {"cwd": start["cwd"]})["config"]
    if any(config.get(key) for key in _SANDBOX_KEYS):
        return start

    return {**start, "sandbox": "workspace-write"}


def create_thread(
    address: str, start: dict[str, ty.Any], name: str
) -> tuple[str, dict[str, ty.Any]]:
    """A new thread on the daemon at *address*, started from *start* (`thread/start`'s
    params, `cwd` included) and named *name*, ready for a terminal to resume; and the
    params it was started with, which may add a sandbox to *start*.

    Codex writes a thread to disk only once something happens in it, and a terminal
    can't resume a thread that isn't on disk. Naming it is enough.
    """
    with connected(address) as connection:
        _require_trust(connection, start["cwd"])
        params = _writable(connection, start)
        thread = connection.ask("thread/start", params)["thread"]["id"]
        connection.ask("thread/name/set", {"threadId": thread, "name": name})
    _log.info("created thread %s on %s", thread, address)
    return thread, params


def resume_thread(address: str, resume: dict[str, ty.Any]) -> None:
    """Load a thread on the daemon at *address* with *resume* (`thread/resume`'s params).

    The daemon keeps a thread loaded after the client that loaded it leaves, so a
    terminal resuming it next joins it with these settings.
    """
    with connected(address) as connection:
        _require_trust(connection, resume["cwd"])
        connection.ask("thread/resume", {**resume, "excludeTurns": True})
    _log.info("loaded thread %s on %s", resume["threadId"], address)


def require_trust(address: str, directory: str, interactive: bool) -> None:
    """Raise Untrusted unless the config of the daemon at *address* trusts *directory* by
    an entry of its own, so a terminal resuming a thread there won't stop at Codex's
    trust prompt. *interactive* accepts the prompt for a folder with no entry of its own,
    though never for one whose entry doesn't trust it.

    Codex may also trust the folder through its repository; lemonaid can't see that, so
    it asks for an entry of the folder's own.
    """
    with connected(address) as connection:
        _require_trust(connection, directory)
        if not interactive and _entry(connection, directory) is None:
            raise Untrusted(
                f"Codex's config has no trust entry for {directory}, so the lemon's new "
                "terminal on the shared daemon may stop at Codex's folder-trust prompt and "
                "wait for someone to answer it. Trust the folder first so it runs "
                "unattended (run `codex` there once and choose to trust it), or pass "
                "--interactive to answer the prompt yourself."
            )


def interrupt(address: str, thread: str) -> bool:
    """Interrupt whatever turn *thread* runs on the daemon at *address*; whether the daemon
    held it. An absent daemon holds nothing and is not started.

    The daemon unloads a thread once it is idle and has had no client for a minute.
    """
    if not socket_path(address).exists():
        return False

    if why := dev_sandbox.refusal(()):  # the daemon serves lemons on both sides
        raise Unreachable(why)

    with connected(address) as connection:
        if thread not in connection.ask("thread/loaded/list", {})["data"]:
            return False

        # An empty turnId interrupts whichever turn runs, or none.
        connection.ask("turn/interrupt", {"threadId": thread, "turnId": ""})
    return True


def set_model(address: str, thread: str, model: str, effort: str) -> None:
    """Run *thread*'s next turn, and those after it, on *model*. A terminal showing the thread
    follows. Codex takes any name here and fails the turn on a wrong one, so check it first."""
    with connected(address, experimental=True) as connection:
        connection.ask(
            "thread/settings/update",
            {"threadId": thread, "model": model, **({"effort": effort} if effort else {})},
        )
    _log.info("set thread %s on %s to %s", thread, address, model)


def wait_unloaded(address: str, thread: str, timeout: float) -> None:
    """Return once the daemon at *address* no longer holds *thread*; Unreachable after
    *timeout* seconds."""
    deadline = time.monotonic() + timeout
    while True:
        with connected(address) as connection:
            if thread not in connection.ask("thread/loaded/list", {})["data"]:
                return

        if time.monotonic() >= deadline:
            raise Unreachable(
                f"the Codex daemon still holds Codex thread {thread} after {timeout:.0f}s"
            )
        time.sleep(_POLL_SECONDS)
