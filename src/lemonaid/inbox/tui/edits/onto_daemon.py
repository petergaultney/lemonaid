"""The inbox key that restarts a Codex lemon on Codex's shared daemon, where the Codex app
can join its thread (`lemonaid lemon restart --onto-daemon`)."""

import typing as ty

from textual.app import App

from ....harness.codex import location
from ....launch.restart import cli as restart
from ... import db


def start(app: App[ty.Any], notification: db.Notification) -> None:
    """Restart *notification*'s lemon onto the daemon in a worker, and say how it went."""
    if notification.metadata.get(location.DAEMON_KEY) is not False:
        app.notify("Only a Codex lemon running its own server moves onto the daemon")
        return

    name = notification.name or notification.channel

    def run() -> None:
        try:
            result = restart.start(notification.channel, force=False, onto_daemon=True)
        except (LookupError, ValueError, OSError) as error:
            app.call_from_thread(app.notify, f"{name}: {error}", severity="warning")
            return

        app.call_from_thread(app.notify, f"{name}: restarting on the daemon ({result['phase']})")

    app.run_worker(run, thread=True, group="onto-daemon")
