"""The events a stream carries: one JSON object for each message or reaction the
gateway sees, in the shape `lemonaid slack events` prints and a filter reads
(docs/slack.md#channels-events-as-json-lines).

Every record has `type` (one of `KINDS`, or `gap`), `channel`, `ts` (the message's), `thread_ts`
("" outside a thread), `user`, `link` and `event_ts`, with Slack's own event under `event`; the socket's owner adds
`channel_name` as it sends one.
"""

import time
import typing as ty

from . import permalink

KINDS: ty.Final = (
    "message",
    "reply",
    "message_changed",
    "message_deleted",
    "reaction_added",
    "reaction_removed",
)
FILTER_KINDS: ty.Final = ("message", "reply")  # a filter's, when its watch names no --event
_NOISE = frozenset({"channel_join", "channel_leave", "message_replied"})


def _link(host: str, channel: str, ts: str, thread: str) -> str:
    return permalink.message_link(permalink.Conversation(host, channel, ""), ts, thread)


def _message(event: dict, host: str) -> dict | None:
    subtype = event.get("subtype") or ""
    if subtype in _NOISE:
        return None

    kind, inner = (
        ("message_changed", event.get("message") or {})
        if subtype == "message_changed"
        else ("message_deleted", event.get("previous_message") or {})
        if subtype == "message_deleted"
        else ("", event)
    )
    channel = event.get("channel") or ""
    ts = inner.get("ts") or event.get("deleted_ts") or event.get("ts") or ""
    thread = inner.get("thread_ts") or ""
    thread = "" if thread == ts else thread
    return {
        "type": kind or ("reply" if thread else "message"),
        "channel": channel,
        "ts": ts,
        "thread_ts": thread,
        "user": inner.get("user") or "",
        "text": inner.get("text") or "",
        "link": _link(host, channel, ts, thread),
        "event_ts": event.get("event_ts") or event.get("ts") or "",
        "event": event,
    }


def _reaction(event: dict, host: str) -> dict | None:
    item = event.get("item") or {}
    if item.get("type") != "message" or not item.get("channel") or not item.get("ts"):
        return None

    return {
        "type": event["type"],
        "channel": item["channel"],
        "ts": item["ts"],
        "thread_ts": "",  # the event does not say; `lemonaid slack message <link>` does
        "user": event.get("user") or "",
        "reaction": event.get("reaction") or "",
        "item_user": event.get("item_user") or "",
        "link": _link(host, item["channel"], item["ts"], ""),
        "event_ts": event.get("event_ts") or "",
        "event": event,
    }


def record(event: dict, host: str) -> dict | None:
    """The stream's record of a gateway event, or None for one no stream carries (typing,
    read markers, a parent's redundant `message_replied` update)."""
    kind = event.get("type")
    if kind == "message":
        return _message(event, host)
    if kind in ("reaction_added", "reaction_removed"):
        return _reaction(event, host)
    return None


def gap(reason: str, **more: object) -> dict:
    """A record saying events may be missing before it, whatever kinds a reader chose."""
    return {"type": "gap", "reason": reason, "at": f"{time.time():.6f}", **more}


def chosen(record: dict, kinds: ty.Collection[str]) -> bool:
    return record.get("type") == "gap" or record.get("type") in kinds
