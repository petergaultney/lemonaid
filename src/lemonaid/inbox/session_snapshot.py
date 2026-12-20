"""Views of the same active notifications at the start of one watcher pass."""

from collections import abc

from ..lemon_watchers import ModelInfo
from . import db, ended

ActiveRow = tuple[str, str, str, float, bool, str | None, str, str | None]
SessionOrder = tuple[int, int, int]  # tmux.navigation.SessionOrder, without importing tmux


def active_sessions(notifications: abc.Iterable[db.Notification]) -> list[ActiveRow]:
    """Every live session with a session ID and directory, switchable or not.

    Stale cleanup archives dead sessions regardless of where they can be switched from.
    Each is (channel, session_id, cwd, created_at, is_unread, tty, message, switch_source).
    A lemon lost with its terminal server, or whose harness crashed, is left out: nothing
    about its pane or tty says anything about it now, and restore needs its row as it is.
    """
    return [
        (
            n.channel,
            n.metadata["session_id"],
            n.metadata["cwd"],
            n.created_at,
            n.is_unread,
            n.metadata.get("tty"),
            n.message,
            n.switch_source,
        )
        for n in notifications
        if n.metadata.get("session_id")
        and n.metadata.get("cwd")
        and not ended.revivable(n.metadata)
    ]


def recorded_sockets(notifications: abc.Iterable[db.Notification]) -> dict[str, str]:
    """Which tmux server each active session was last seen on.

    The watcher asks tmux whether a pane is still there, and a pane on
    another server is absent from this one's listing for reasons that have
    nothing to do with the session being alive.
    """
    return {
        n.channel: socket
        for n in notifications
        if n.switch_source == "tmux" and (socket := n.metadata.get("tmux_socket"))
    }


def recorded_tmux_session_orders(
    notifications: abc.Iterable[db.Notification],
) -> dict[str, SessionOrder]:
    """Each active channel's tmux identity, if recorded by its own hook."""
    orders: dict[str, SessionOrder] = {}
    for notification in notifications:
        if notification.switch_source != "tmux":
            continue

        value = notification.metadata.get("tmux_session_order")
        if (
            isinstance(value, list)
            and len(value) == 3
            and all(isinstance(part, int) for part in value)
        ):
            orders[notification.channel] = (value[0], value[1], value[2])
    return orders


def recorded_tmux_pane_ids(notifications: abc.Iterable[db.Notification]) -> dict[str, str]:
    """Each active channel's recorded tmux pane id, if its own hook recorded one."""
    return {
        n.channel: value[0]
        for n in notifications
        if n.switch_source == "tmux"
        and isinstance(value := n.metadata.get("tmux_pane_identity"), list)
        and value
        and isinstance(value[0], str)
    }


def recorded_models(notifications: abc.Iterable[db.Notification]) -> dict[str, ModelInfo]:
    return {
        n.channel: ModelInfo(provider, model)
        for n in notifications
        if isinstance((provider := n.metadata.get("model_provider")), str)
        and isinstance((model := n.metadata.get("model")), str)
        and model
    }
