"""Starts a scout host in place of one in a harness's sandbox that was asked to restart.

Such a host, which only an older lemonaid can have started, stops then (`scout_host._main`).
Only a process outside that sandbox can start the next one, so the command that asks starts
this first.
"""

import argparse
import os
import subprocess
import sys
import time

from ..log import LOG_PATH, get_logger
from . import command_record, scout_start

_log = get_logger("watch.host_successor")
_WAIT_SECONDS = 90.0  # longer than a host takes to stop its scouts and run the new version


def start(host: int) -> bool:
    """Watch over the restart of the host with pid *host*, in the background; False if nothing
    could be started to."""
    if os.environ.get(scout_start.NO_HOST):
        return False

    try:
        with LOG_PATH.open("a") as log:
            subprocess.Popen(
                [sys.executable, "-m", "lemonaid", "watch", "succeed-host", str(host)],
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=log,
                start_new_session=True,
            )
    except OSError as error:
        _log.warning("could not watch the scout host restart: %s", error)
        return False

    return True


def succeed(host: int, wait: float = _WAIT_SECONDS) -> None:
    """Start a host if the one with pid *host* exits within *wait* seconds. One that restarts
    keeps its pid."""
    deadline = time.monotonic() + wait
    while command_record.process_start(host):
        if time.monotonic() >= deadline:
            return

        time.sleep(1)
    scout_start.ensure_host()


def add_parser(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser("succeed-host", help=argparse.SUPPRESS)
    parser.add_argument("host", type=int)
    parser.set_defaults(func=lambda a: succeed(a.host))
