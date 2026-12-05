"""Codex's shared app-server daemon, which a lemon's terminal and the Codex app can both join.

A lemon hosted there runs its thread in the daemon, not in its terminal's process, so its
hooks run under the daemon and carry no pane of their own. lemonaid therefore creates
the thread itself and has the terminal resume it by ID (`launch/hosted.py`); the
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

from ...log import get_logger
from . import app_server, daemon_setup

_log = get_logger("codex.daemon")

_TIMEOUT = 15.0
_START_TIMEOUT = 30.0
_POLL_SECONDS = 5.0
SCHEME = "unix://"


class Unreachable(Exception):
    pass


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
    """Start the daemon if it isn't running; Codex does nothing when it is."""
    codex = shutil.which("codex")
    if codex is None or os.environ.get(app_server.NO_APP_SERVER):
        raise Unreachable("the Codex daemon isn't running, and codex can't be run to start it")

    try:
        subprocess.run(
            [codex, "app-server", "daemon", "start"],
            capture_output=True,
            text=True,
            check=True,
            timeout=_START_TIMEOUT,
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as error:
        raise Unreachable(f"could not start the Codex daemon: {error}") from error


class _Connection:
    def __init__(self, socket: Path) -> None:
        self._ws = websocket_client.unix_connect(str(socket), open_timeout=_TIMEOUT)
        self._ids = 0
        self.ask("initialize", {"clientInfo": {"name": "lemonaid", "version": "0"}})
        self._ws.send(json.dumps({"method": "initialized"}))

    def ask(self, method: str, params: dict[str, ty.Any]) -> dict[str, ty.Any]:
        self._ids += 1
        self._ws.send(json.dumps({"id": self._ids, "method": method, "params": params}))
        while True:  # notifications the daemon sends every client are skipped
            reply = json.loads(self._ws.recv(timeout=_TIMEOUT))
            if reply.get("id") != self._ids:
                continue
            if "error" in reply:
                raise Unreachable(f"{method}: {reply['error'].get('message', reply['error'])}")

            return reply["result"]

    def close(self) -> None:
        self._ws.close()


@contextlib.contextmanager
def _connected(address: str) -> abc.Iterator[_Connection]:
    socket = socket_path(address)
    if not socket.exists():
        _start()

    try:
        connection = _Connection(socket)
    except (OSError, TimeoutError, websocket_errors.WebSocketException) as error:
        raise Unreachable(f"could not reach the Codex daemon at {socket}: {error}") from error

    try:
        yield connection
    except (OSError, TimeoutError, KeyError, websocket_errors.WebSocketException) as error:
        raise Unreachable(f"the Codex daemon did not answer: {error}") from error
    finally:
        connection.close()


def _require_trust(connection: _Connection, directory: str) -> None:
    """Raise Untrusted if Codex's saved config has an entry for *directory* itself, by its
    real path or the one given, that doesn't trust it.

    A folder without an entry of its own is Codex's to judge, by its repository; if a
    terminal then stops at the trust prompt, the startup-dialog check reports it.
    """
    projects = connection.ask("config/read", {"cwd": directory})["config"].get("projects") or {}
    keys = (os.path.realpath(directory), directory)
    entry = next((projects[key] for key in keys if key in projects), None)
    if entry is not None and entry.get("trust_level") != "trusted":
        raise Untrusted(
            f"Codex's config doesn't trust {directory}, so a lemon on its shared daemon would "
            "stop at Codex's folder-trust prompt. Trust the folder first: run `codex` there "
            "once and choose to trust it."
        )


def create_thread(address: str, start: dict[str, ty.Any], name: str) -> str:
    """A new thread on the daemon at *address*, started with *start* (`thread/start`'s
    params, `cwd` included) and named *name*, ready for a terminal to resume.

    Codex writes a thread to disk only once something happens in it, and a terminal
    can't resume a thread that isn't on disk. Naming it is enough.

    Codex itself saves the folder as trusted when the new thread may write to it.
    """
    with _connected(address) as connection:
        _require_trust(connection, start["cwd"])
        thread = connection.ask("thread/start", start)["thread"]["id"]
        connection.ask("thread/name/set", {"threadId": thread, "name": name})
    _log.info("created thread %s on %s", thread, address)
    return thread


def resume_thread(address: str, resume: dict[str, ty.Any]) -> None:
    """Load a thread on the daemon at *address* with *resume* (`thread/resume`'s params).

    The daemon keeps a thread loaded after the client that loaded it leaves, so a
    terminal resuming it next joins it with these settings.
    """
    with _connected(address) as connection:
        _require_trust(connection, resume["cwd"])
        connection.ask("thread/resume", {**resume, "excludeTurns": True})
    _log.info("loaded thread %s on %s", resume["threadId"], address)


def require_trust(address: str, directory: str) -> None:
    """Raise Untrusted if the config of the daemon at *address* doesn't trust *directory*
    (`_require_trust`)."""
    with _connected(address) as connection:
        _require_trust(connection, directory)


def wait_unloaded(address: str, thread: str, timeout: float) -> None:
    """Return once the daemon at *address* no longer holds *thread*; Unreachable after
    *timeout* seconds."""
    deadline = time.monotonic() + timeout
    while True:
        with _connected(address) as connection:
            if thread not in connection.ask("thread/loaded/list", {})["data"]:
                return

        if time.monotonic() >= deadline:
            raise Unreachable(f"the Codex daemon still holds thread {thread} after {timeout:.0f}s")
        time.sleep(_POLL_SECONDS)
