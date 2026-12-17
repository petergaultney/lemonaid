"""`lemonaid slack events`, a channel's events as JSON lines on stdout, and `lemonaid slack
message`, the one message a link names. Both only read.
"""

import argparse
import contextlib
import json
import signal
import sys
import threading
import typing as ty
from collections import abc

from . import (
    api,
    config,
    events,
    gateway,
    gateway_socket,
    host,
    permalink,
    session,
    signed_out,
    streams,
    wake_text,
)

_LOOK = 0.5
_EXTRA = "uv tool install 'lemonaid-inbox[slack]'"


def _signed_in() -> session.Session:
    current = session.load()
    if problem := signed_out.problem(current):
        sys.exit(problem)

    assert current is not None  # problem() names a missing session
    return current


def stream(
    channels: abc.Collection[str],
    kinds: abc.Collection[str],
    out: ty.TextIO,
    stop: threading.Event,
) -> None:
    """Print each chosen event in *channels* (`streams.ALL` for all) to *out* until *stop*,
    holding the gateway socket unless another process does."""
    state, reader = gateway.State(), streams.Reader(channels)
    settings = config.parse(host.table())
    try:
        while True:
            gateway.tick(state, True, settings)
            for record in reader.drain():
                if events.chosen(record, kinds):
                    out.write(json.dumps(record) + "\n")
            out.flush()
            if stop.wait(_LOOK):
                return
    finally:
        reader.close()
        gateway.join(state)


def _channel(link: str) -> str:
    conversation = permalink.parse(link)
    if conversation.ts:
        raise argparse.ArgumentTypeError(f"give a channel's link, not a message's: {link}")

    return conversation.channel


def _cmd_events(args: argparse.Namespace) -> None:
    _signed_in()
    settings = config.parse(host.table())
    if not settings.push:
        sys.exit(
            "The event stream reads lemonaid's Slack socket, which is off ([slack] push = false)"
        )
    if not gateway_socket.available():
        sys.exit(
            f"The event stream reads lemonaid's Slack socket, which needs the slack extra: {_EXTRA}"
        )

    if bool(args.channels) == args.all:
        sys.exit("Give channel links, or --all for every channel, not both")

    channels = [streams.ALL] if args.all else args.channels
    for signum in (signal.SIGTERM, signal.SIGHUP):  # a closed window or `kill` still cleans up
        signal.signal(signum, lambda *_: sys.exit(0))
    with contextlib.suppress(KeyboardInterrupt, BrokenPipeError):
        stream(channels, set(args.event or events.KINDS), sys.stdout, threading.Event())


def _find(current: session.Session, channel: str, ts: str) -> dict | None:
    """The message *ts*: `conversations.replies` from it finds a reply or a thread's root, and
    `conversations.history` up to it a post with no thread."""
    for method, params in (
        ("conversations.replies", {"ts": ts, "oldest": ts, "limit": "10"}),
        ("conversations.history", {"latest": ts, "limit": "1"}),
    ):
        try:
            found = api.call(current, method, channel=channel, inclusive="true", **params)
        except api.Failed:
            continue
        if matched := [m for m in found.get("messages") or [] if m.get("ts") == ts]:
            return matched[0]
    return None


def _describe(message: dict, current: session.Session, link: str) -> dict:
    name = wake_text.namer(current)
    return {
        "link": link,
        "ts": message["ts"],
        "thread_ts": message.get("thread_ts") or "",
        "user": message.get("user") or "",
        "author": name(message["user"]) if message.get("user") else "",
        "text": wake_text.plain(message, name),
        "reactions": [
            {"name": r.get("name"), "count": r.get("count"), "users": r.get("users") or []}
            for r in message.get("reactions") or []
        ],
        "reply_count": message.get("reply_count") or 0,
        "message": message,
    }


def _cmd_message(args: argparse.Namespace) -> None:
    try:
        conversation, ts = permalink.parse(args.link), permalink.message_ts(args.link)
    except ValueError as error:
        sys.exit(str(error))

    current = _signed_in()
    try:
        message = _find(current, conversation.channel, ts)
    except api.Expired:
        signed_out.mark(current)
        sys.exit(signed_out.problem(current) or "Slack refused the session")
    except api.Unavailable as error:
        sys.exit(f"Could not reach Slack: {error}")
    if message is None:
        sys.exit(f"Slack has no message at {args.link} that this session can read")

    found = _describe(
        message, current, permalink.message_link(conversation, ts, message.get("thread_ts", ""))
    )
    if args.json:
        print(json.dumps(found))
        return

    print(f"{found['author'] or 'a bot'}: {found['link']}")
    print("\n".join(f"> {line}" for line in (found["text"] or "(no text)").splitlines()))
    if found["reactions"]:
        print("Reactions: " + ", ".join(f":{r['name']}: {r['count']}" for r in found["reactions"]))
    if found["reply_count"]:
        print(f"Replies: {found['reply_count']}")


def add_parsers(commands: argparse._SubParsersAction) -> None:
    listen = commands.add_parser(
        "events",
        help="Print channels' message and reaction events as JSON lines, until interrupted",
    )
    listen.add_argument("channels", nargs="*", type=_channel, metavar="CHANNEL_LINK")
    listen.add_argument("--all", action="store_true", help="every channel you are in")
    listen.add_argument(
        "--event", action="append", choices=events.KINDS, help="only these kinds (repeatable)"
    )
    listen.set_defaults(func=_cmd_events)
    message = commands.add_parser("message", help="Show the message a Slack link names")
    message.add_argument("link")
    message.add_argument("--json", action="store_true", help="as one JSON object")
    message.set_defaults(func=_cmd_message)
