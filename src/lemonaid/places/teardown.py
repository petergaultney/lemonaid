"""Tearing down a tmux session and the places it occupies.

Ordering matters here, because the caller is usually standing inside the thing
being destroyed. You have to be moved out before anything is removed, and the
removal itself is slow enough (dependency trees, large working copies) that
waiting on it defeats the purpose. So teardown switches every client away first,
then does the work in a detached process.
"""

import shlex
import subprocess
import sys
from collections import abc
from pathlib import Path

from ..front_end import tmux
from ..launch import codex_hosted_stop
from ..log import get_logger
from . import escape, hooks, inbox_cleanup, ownership, windows

_log = get_logger("places.teardown")

_REAP_TIMEOUT_SECONDS = 1800  # a large working copy can take a while to remove
_STAMP = '"--- $(date +%Y-%m-%dT%H:%M:%S%z)"'  # expanded by the reaper's shell, when it runs


def reap_log_path() -> Path:
    return tmux.navigation.get_state_path() / "reap.log"


def _reaper_session_name(what: str) -> str:
    """A recognizable name, so a stuck teardown is findable in `tmux ls`.

    *what* is the session being killed, or the places being released when there is
    no session - two sessionless tosses running at once would otherwise ask tmux
    for the same name.
    """
    return "_lma_reap_" + "".join(c if c.isalnum() else "-" for c in what)[:40]


def _release_commands(places: abc.Sequence[ownership.Place], log: str) -> list[str]:
    """One destroy invocation per place, skipping what there's nothing to do for.

    A place whose directory is already gone needs no release - that is the normal
    state for a session outliving its worktree, not a failure. A root with no
    destroy hook has nothing to run either.
    """
    return [
        f"( cd {shlex.quote(str(place.root.path))} && "
        f"{{ {hooks.substitute(place.root.destroy, key=place.key)} ; }} ) >> {log} 2>&1"
        for place in places
        if place.root.destroy and place.exists
    ]


def _interrupt_commands(hosted: abc.Mapping[str, str], log: str) -> list[str]:
    """Interrupt each hosted thread ({thread: daemon address}) on its daemon; see `codex_hosted_stop`."""
    return [
        shlex.join(
            [sys.executable, "-m", "lemonaid", "codex", "interrupt", thread, "--address", address]
        )
        + f" >> {log} 2>&1"
        for thread, address in hosted.items()
    ]


def _spawn_reaper(
    session: str,
    places: abc.Sequence[ownership.Place],
    cwd: Path,
    window: str = "",
    requester: str = "",
    hosted: abc.Mapping[str, str] = {},
) -> str | None:
    """Kill *session* if there is one and release *places*, outliving this process.

    A throwaway tmux session hosts the work: it survives the caller's shell
    exiting, and tmux is already a dependency. The session is killed before any
    directory is released because the caller's shell has its working directory
    inside one of them, and a process still holding a file there can make the
    removal fail. *window* is the caller's own window when that closes on its
    own rather than with a session: killing it ends the caller, so it too is
    left to the reaper. So are the *hosted* threads to interrupt on Codex's daemon, since
    the caller may be one of them.

    The reaper has no terminal anyone will look at, so it appends to a log, stamping
    when it starts and finishes and naming *requester*, who asked for the toss.
    """
    log = shlex.quote(str(reap_log_path()))
    what = session or ", ".join(place.key for place in places)
    reaper = _reaper_session_name(what)
    asked = f"tossing {what}" + (f" for {requester}" if requester else "")
    script = "; ".join(
        [
            f"echo {_STAMP}{shlex.quote(f' {asked} ---')} >> {log}",
            *(
                [f"tmux kill-session -t {shlex.quote('=' + session)} >> {log} 2>&1"]
                if session
                else []
            ),
            *([f"tmux kill-window -t {shlex.quote(window)} >> {log} 2>&1"] if window else []),
            *_interrupt_commands(hosted, log),
            *_release_commands(places, log),
            f"echo {_STAMP}{shlex.quote(f' done {what} ---')} >> {log}",
            f"tmux kill-session -t {shlex.quote('=' + reaper)}",
        ]
    )

    try:
        tmux.run(
            [
                "new-session",
                "-d",
                "-s",
                reaper,
                "-c",
                str(cwd),
                # Separate argv elements: tmux execs these itself rather than
                # handing them to a shell, so a single "sh -c ..." string would be
                # looked up as a program by that literal name and fail silently.
                "sh",
                "-c",
                script,
            ],
            check=True,
        )
    except (OSError, subprocess.CalledProcessError) as e:
        why = (getattr(e, "stderr", None) or "").strip() or e
        _log.warning("could not spawn a reaper for %r: %s", what, why)
        return f"Could not start teardown of {what!r}: {why}"

    return None


def concerns(place: ownership.Place) -> list[str]:
    """Reasons not to destroy *place* without being asked twice.

    The root's inspect hook decides what counts - lemonaid has no opinion about
    what makes a directory worth keeping. A directory that is already gone can
    hold nothing worth keeping.
    """
    if not place.exists:
        return []

    return [line for line in [hooks.inspect(place.root, place.directory)] if line]


def _reaper_cwd(places: abc.Sequence[ownership.Place]) -> Path:
    """Somewhere for the reaper to sit that isn't a directory it's removing."""
    return next((place.root.path for place in places), Path.home())


def toss(
    session: str,
    places: abc.Sequence[ownership.Place],
    partial: windows.Planned = {},  # noqa: B006 - read only
    requester: str = "",
) -> str | None:
    """Kill *session*, close the *partial* windows, and release *places* for *requester*.

    Clients are moved out of harm's way first: out of *session*, and off each
    closing window onto another in its own session. The caller has checked the
    plan against tmux just before this (`target.changed_since`); nothing here
    looks again. An empty *session* with no windows releases the places without
    killing anything - a directory that never had a session is still worth
    releasing.

    Returns an error message on failure, or None once teardown is under way.
    Teardown itself finishes after this returns; see `reap_log_path`.
    """
    if session and (error := escape.evacuate(session)):
        return error

    if partial and (error := windows.move_clients_off(partial)):
        return error

    snapshot = inbox_cleanup.capture(session, places, partial)
    hosted = codex_hosted_stop.find(inbox_cleanup.rows(snapshot))

    # The caller's own window is left to the reaper: closing it here would end
    # this process before the directory is released.
    own = windows.own_window() if partial else ""
    if partial and (failed := windows.close(w for w in partial if w != own)):
        return f"Could not close {', '.join(failed)}; the directory was not released."

    error = _spawn_reaper(
        session, places, _reaper_cwd(places), own if own in partial else "", requester, hosted
    )
    if error:
        return error

    inbox_cleanup.finish(snapshot)
    inbox_cleanup.archive_briefs(snapshot)
    return None
