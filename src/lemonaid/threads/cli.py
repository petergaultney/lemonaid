"""What a lemon does in its brief's threads: `brief ask`, `brief reply` and `brief settle`."""

import argparse
import datetime
import sys

from ..brief import command, now, now_edit, status, verbs_cli
from . import editing, reading, record


def _number(value: str) -> int:
    return int(value.strip().lower().removeprefix("t"))


def _said(args: argparse.Namespace) -> str:
    return sys.stdin.read() if args.markdown == "-" else args.markdown


def _needs_heading(text: str) -> str:
    return now.parse(status.split(text).now).needs_label


def _cmd_ask(args: argparse.Namespace) -> None:
    said, at = _said(args), datetime.datetime.now()

    def change(text: str) -> str:
        after, number = editing.started(text, said, reading.lemon_name(text), at)
        [entry] = [each for each in reading.entries(after) if each.number == number]
        return now_edit.add(after, _needs_heading(after), record.need(entry))

    verbs_cli.edited(args, change)


def _cmd_reply(args: argparse.Namespace) -> None:
    said, at = _said(args), datetime.datetime.now()
    verbs_cli.edited(
        args,
        lambda text: editing.replied(text, args.number, said, reading.lemon_name(text), at),
    )


def _without_need(text: str, number: int) -> str:
    """*text* less the Needs bullet that points to thread *number*, if the lemon started it."""
    entry = next(each for each in reading.entries(text) if each.number == number)
    bullet = record.need(entry)
    needs = now.parse(status.split(text).now).needs.splitlines()
    if not entry.turns[0].lemon or not any(line[2:].strip() == bullet for line in needs):
        return text

    return now_edit.remove(text, bullet, _needs_heading(text))


def _cmd_settle(args: argparse.Namespace) -> None:
    at = datetime.datetime.now()
    verbs_cli.edited(
        args,
        lambda text: _without_need(
            editing.settled(text, args.number, args.reason, at), args.number
        ),
    )


def add_parsers(subparsers: argparse._SubParsersAction) -> None:
    ask = command.parser(
        subparsers,
        "ask",
        f"Start a thread with your user in the brief's `## {reading.HEADING}`, and point to it"
        " from Needs",
    )
    ask.add_argument("markdown", help="What to ask or say; - reads it from stdin")
    ask.set_defaults(func=_cmd_ask)

    reply = command.parser(subparsers, "reply", f"Reply in a thread in `## {reading.HEADING}`")
    reply.add_argument("number", type=_number, help="The thread's number, such as 3 or T3")
    reply.add_argument("markdown", help="What to say; - reads it from stdin")
    reply.set_defaults(func=_cmd_reply)

    settle = command.parser(
        subparsers,
        "settle",
        "Say a thread needs nothing more from you: it is collapsed, and no longer holds your turn",
    )
    settle.add_argument("number", type=_number, help="The thread's number, such as 3 or T3")
    settle.add_argument("reason", nargs="?", default="", help="Why, in a few words")
    settle.set_defaults(func=_cmd_settle)
