"""Which attached tmux client a jump moves: the one a person is looking at."""

from collections import abc

Query = abc.Callable[..., str]  # runs a tmux command on the server in question, its stdout


def choose(query: Query, explicit: str, source_pane: str) -> str:
    """*explicit* when it is attached; else the sole terminal client showing a session that
    holds *source_pane*, or with no source pane the sole terminal client on the server.
    Raises LookupError for none or several, rather than guess."""
    clients = query(
        "list-clients",
        "-f",
        "#{==:#{client_control_mode},0}",  # lemonaid's own label client is not a terminal
        "-F",
        "#{client_name}|#{session_name}",
    )
    rows = [line.split("|", 1) for line in clients.splitlines() if "|" in line]
    if explicit:
        if explicit not in [row[0] for row in rows]:
            raise LookupError(f"No attached tmux client {explicit!r}")

        return explicit

    if source_pane:
        panes = query("list-panes", "-a", "-F", "#{pane_id}|#{session_name}")
        sessions = {
            parts[1]
            for line in panes.splitlines()
            if len(parts := line.split("|", 1)) == 2 and parts[0] == source_pane
        }
        rows = [row for row in rows if row[1] in sessions]
    if len(rows) != 1:
        choices = ", ".join(row[0] for row in rows) or "none"
        raise LookupError(f"Expected one attached tmux client; found {choices}")

    return rows[0][0]
