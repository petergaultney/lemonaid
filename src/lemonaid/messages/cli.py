"""CLI delivery of Markdown messages to briefs attached to lemon channels."""

import argparse
import datetime
import os
import shlex
import sqlite3
import sys
from collections import abc
from pathlib import Path

from .. import brief, lineage, po_box, po_box_config
from ..brief import po_box_switch
from ..config import load_config
from ..inbox import db
from ..launch.restart import state
from ..log import get_logger
from ..watch import push_scout, registry, wait_state
from . import (
    codex_delivery,
    dead_letters,
    mailbox_command,
    receipts,
    service,
    service_cli,
    store,
    tell_delivery,
    waiter,
)

_log = get_logger("messages.cli")
_MAILBOX_WATCH = [*mailbox_command.WATCH, "--self"]


def _fail(message: str) -> None:
    print(message, file=sys.stderr)
    raise SystemExit(1)


def _attachment(conn: sqlite3.Connection, channel: str) -> Path:
    brief.attached.claim_pending(conn)
    path = brief.attached.by_channel(conn, [channel]).get(channel)
    if path is None:
        _fail(f"No brief attached to {channel!r}; attach one before messaging")

    return path


def _linked(conn: sqlite3.Connection, args: argparse.Namespace) -> str:
    """The Lemon-ID of the caller's parent, or of its child `--child` names."""
    try:
        own = brief.lemon.own_id(conn, args.channel or "")
        if args.parent:
            parent = lineage.links.parent_of(conn, own)
            if not parent:
                _fail(f"{own} has no parent link; `lemonaid lemon parent --self --set <parent>`")

            return parent

        child = brief.lemon.lemon_id(conn, args.child)
    except (LookupError, ValueError, brief.store.ChangedUnderneath) as error:
        _fail(str(error))
        raise

    if lineage.links.parent_of(conn, child) != own:
        _fail(f"{child} is not a child of {own}")

    return child


def _sending_lemon(conn: sqlite3.Connection, explicit_channel: str) -> tuple[str, Path | None, str]:
    """(channel, attached brief, Lemon-ID) of the sender; no brief and "" when it has none."""
    channel = brief.lemon.self_channel(conn, explicit_channel, os.environ.get("USER") or "unknown")
    path = brief.attached.by_channel(conn, [channel]).get(channel)
    if path is None:
        return channel, None, ""

    try:
        return channel, path, brief.identity.ensure(conn, path)
    except (ValueError, brief.store.ChangedUnderneath) as error:
        _fail(str(error))
        raise


def _from(channel: str, path: Path | None, lemon_id: str) -> str:
    return f"{lemon_id} ({channel}, {path.name})" if path else channel


def _sender(conn: sqlite3.Connection, explicit_channel: str) -> str:
    return _from(*_sending_lemon(conn, explicit_channel))


def _tell_po_box(
    args: argparse.Namespace,
    message: str,
    config: po_box_config.PoBoxConfig,
    send: abc.Callable[[str, str, po_box.tell.ReplyFor], None],
) -> None:
    """*send* gets the body, the sender, and the sender's reply address for a folder."""
    with db.connect() as conn:
        channel, path, lemon_id = _sending_lemon(conn, args.channel or "")
    send(
        sys.stdin.read() if message == "-" else message,
        _from(channel, path, lemon_id),
        lambda folder: (
            po_box_switch.reply_address(
                path, lemon_id, folder, config, datetime.datetime.now(datetime.UTC)
            )
            if path
            else ""
        ),
    )


def _tell_po_box_named(args: argparse.Namespace, message: str, missing: str) -> None:
    config = load_config().po_box
    folders = po_box_config.attached(config)
    if not folders:
        _fail(missing)

    boxes = po_box.tell.boxes_named(folders, args.target, datetime.datetime.now(datetime.UTC))
    if not boxes:
        _fail(
            f"{missing}\nA lemon on another machine is reached at its PO box address,"
            " <owner>/<Lemon-ID>; `lemonaid po-box list` shows them."
        )
    if len(boxes) > 1:
        _fail(
            f"{missing}\nSeveral PO boxes go by {args.target}; tell one of them:"
            + "".join(f"\n  {card.address}" for _, card in boxes)
        )

    folder, card = boxes[0]
    print(f"No lemon on this machine is {args.target}; sending to {card.address}.", file=sys.stderr)
    _tell_po_box(
        args,
        message,
        config,
        lambda body, sender, reply_for: po_box.tell.send_to_box(
            folder, card, body, sender, reply_for, po_box.seal.signer(config)
        ),
    )


def _report(delivery: tell_delivery.Delivery, sender: str, lemon_id: str, prefix: str = "") -> None:
    print(receipts.message_id(delivery.message), flush=True)  # before the warning, even when piped
    if delivery.line:
        print(prefix + delivery.line, file=sys.stderr)
    if not delivery.will_read:
        dead_letters.record(sender, lemon_id, delivery.state, delivery.line, delivery.message)


def _wake_parent(lemon_id: str, message: str, sender: str, urgent: bool) -> None:
    """Send *message* to the nearest lemon above *lemon_id* that reads it or can be woken."""
    with db.connect() as conn:
        above = [
            tell_delivery.by_id(conn, each) for each in lineage.links.ancestors(conn, lemon_id)
        ]
    body = f"This was meant for {lemon_id}, which can't be woken.\n\n{message}"
    for to in above:
        try:
            delivery = tell_delivery.deliver(to, body, sender, wake_it=True, urgent=urgent)
        except ValueError as error:
            _fail(str(error))
        _report(delivery, sender, to.lemon_id, f"{to.lemon_id}: ")
        if delivery.will_read:
            return

        if not delivery.unwakeable:
            raise SystemExit(1)

    _fail(
        f"no lemon above {lemon_id} can be woken"
        if above
        else f"{lemon_id} has no parent; tell your user instead"
    )


def cmd_tell(args: argparse.Namespace) -> None:
    linked = args.parent or args.child
    message = args.target if linked and args.message is None else args.message
    if (not linked and not args.target) or message is None:
        _fail(
            "Usage: lemonaid tell (<lemon-id-or-channel-or-brief> | <owner>/<lemon> | --parent | --child <lemon>) <message>"
        )
    if not linked and po_box.tell.is_address(args.target):
        config = load_config().po_box
        _tell_po_box(
            args,
            message,
            config,
            lambda body, sender, reply_for: po_box.tell.send(
                args.target, body, sender, reply_for, config
            ),
        )
        return

    if args.wake_parent and linked:
        _fail("--wake-parent names its lemon itself; drop --parent or --child")

    try:
        with db.connect() as conn:
            to = (
                tell_delivery.by_id(conn, _linked(conn, args))
                if linked
                else tell_delivery.resolve(conn, args.target)
            )
    except brief.lemon.NoLemon as error:
        if linked or args.wake or args.wake_parent:
            _fail(str(error))
        _tell_po_box_named(args, message, str(error))
        return
    except LookupError as error:
        _fail(str(error))

    with db.connect() as conn:
        sender = _sender(conn, args.channel or "")
    text = sys.stdin.read() if message == "-" else message
    if args.wake_parent:
        _wake_parent(to.lemon_id, text, sender, args.urgent)
        return

    try:
        delivery = tell_delivery.deliver(to, text, sender, wake_it=args.wake, urgent=args.urgent)
    except ValueError as error:
        _fail(str(error))
    _report(delivery, sender, to.lemon_id)
    if not delivery.will_read:
        raise SystemExit(1)


def own_lemon(explicit_channel: str) -> tuple[str, str]:
    """(channel, Lemon-ID) of the calling lemon; exits with a message if it has no brief."""
    with db.connect() as conn:
        try:
            channel = brief.lemon.self_channel(conn, explicit_channel)
        except LookupError as error:
            _fail(str(error))
        brief_path = _attachment(conn, channel)
        try:
            return channel, brief.identity.ensure(conn, brief_path)
        except (ValueError, brief.store.ChangedUnderneath) as error:
            _fail(str(error))
            raise


def _take_and_print(mailbox: Path, channel: str, boxes: po_box_config.PoBoxConfig):
    with state.admission(channel) as allowed:
        if not allowed:
            return None
        result = store.take_next(mailbox) or po_box.inbox.take_own(
            mailbox, boxes, po_box.verdict.judge(boxes, mailbox, po_box.github_keys.from_github)
        )
        if result is not None:
            path, message = result
            try:
                print(message, end="" if message.endswith("\n") else "\n")
                sys.stdout.flush()
            except (OSError, UnicodeError):
                store.restore(path)
                raise
        return result


def _receive(args: argparse.Namespace, wait: bool) -> None:
    channel, lemon_id = own_lemon(args.channel or "")
    mailbox = store.mailbox_for_id(lemon_id)
    boxes = load_config().po_box

    if wait and wait_state.is_armed(lemon_id):
        print(
            f"{'push scout' if push_scout.running(lemon_id) else 'watcher'} running; "
            "it watches your mailbox, nothing to rearm"
        )
        return

    if wait:

        def still_attached() -> bool:
            with db.connect() as conn:
                current = brief.attached.by_channel(conn, [channel]).get(channel)
                if current is None or not current.is_file():
                    return False
                try:
                    now_id = brief.identity.from_path(current)
                except ValueError as error:
                    _log.warning("Invalid attached brief %s: %s", current, error)
                    return False

                if now_id != lemon_id and brief.lemon.current(conn, lemon_id) == now_id:
                    raise ValueError(f"Lemon-ID changed to {now_id}; rearm the waiter")

                return now_id == lemon_id

        codex_thread = args.codex_thread or codex_delivery.own_thread(channel)
        try:
            with (
                waiter.armed(mailbox),
                registry.registered(
                    "mailbox",
                    (lemon_id,),
                    channel,
                    shlex.join(getattr(args, "invocation", None) or _MAILBOX_WATCH),
                    lemon=lemon_id,
                ),
            ):
                result = store.watch_next(
                    mailbox,
                    still_attached,
                    args.timeout,
                    find=(
                        (
                            lambda mailbox: codex_delivery.deliver_next(
                                mailbox, codex_thread, service.ensure_running
                            )
                        )
                        if codex_thread
                        else lambda mailbox: _take_and_print(mailbox, channel, boxes)
                    ),
                )
        except (ValueError, TimeoutError, RuntimeError, waiter.AlreadyArmed) as error:
            _fail(str(error))

        if codex_thread:
            print(result[1], end="")
            return
    else:
        result = _take_and_print(mailbox, channel, boxes)

    if result is None:
        raise SystemExit(1)


def cmd_next(args: argparse.Namespace) -> None:
    _receive(args, wait=False)


def cmd_watch(args: argparse.Namespace) -> None:
    _receive(args, wait=True)


_TELL_EPILOG = """\
The message is always queued. tell then says on stderr whether the recipient
will read it. A lemon whose harness exited, or an idle Claude with no mailbox
waiter, is started on a prompt to read its mailbox, unless it is done or
archived ([messages] autoresume). --wake starts a done or archived lemon too,
putting back its brief, directory and tmux session as `lemon resume
--recreate` does; rerunning a tell with --wake doesn't queue the message
twice. tell exits 1 when the recipient still won't read it. On exit 1, don't
resend or wait for a reply; follow the next step that line gives.
"""


def add_tell_parser(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "tell",
        help="Send a Markdown message to a lemon's mailbox",
        epilog=_TELL_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--parent", action="store_true", help="Send to this lemon's parent")
    group.add_argument(
        "--child",
        metavar="LEMON",
        help="Send to this lemon's child (a Lemon-ID, channel, or brief)",
    )
    waking = parser.add_mutually_exclusive_group()
    waking.add_argument(
        "--wake",
        action="store_true",
        help="Start the recipient even if it is done or archived",
    )
    waking.add_argument(
        "--wake-parent",
        action="store_true",
        help="Send to the nearest lemon above the target that reads it or can be woken, waking "
        "it if needed; for a target that can't be woken itself",
    )
    parser.add_argument("--channel", help="Sender channel, overriding self detection")
    parser.add_argument(
        "--urgent",
        action="store_true",
        help="Mark the message urgent: a busy Codex lemon on the shared daemon gets it in its "
        "running turn, with [codex] steer_urgent_mail on",
    )
    parser.add_argument(
        "target",
        nargs="?",
        help="Stable lemon ID, channel, attached brief name, or owner/lemon for another machine's lemon with a PO box",
    )
    parser.add_argument("message", nargs="?", help="Message text")
    parser.set_defaults(func=cmd_tell)


def _add_receive_parsers(subparsers: argparse._SubParsersAction) -> None:
    for name, command, help_text in (
        ("next", cmd_next, "Print and handle the next message, if any"),
        ("watch", cmd_watch, "Wait for one message, print it, and handle it"),
    ):
        parser = subparsers.add_parser(name, help=help_text)
        parser.add_argument("--self", dest="self_target", action="store_true", required=True)
        parser.add_argument("--channel", help="This lemon's channel, overriding self detection")
        if name == "watch":
            parser.add_argument("--timeout", type=float, help="Maximum seconds to wait")
            parser.add_argument(
                "--codex-thread",
                metavar="THREAD",
                help="Queue the message into this Codex thread (default: $CODEX_THREAD_ID when watching that thread)",
            )
        parser.set_defaults(func=command, codex_thread="")


def cmd_receipt(args: argparse.Namespace) -> None:
    for message in args.messages:
        print(f"{message} {receipts.receipt(message)}")


def setup_parser(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        mailbox_command.COMMAND,
        help="Read the messages `tell` sends to this lemon",
        description="A lemon's mailbox holds the messages sent to it with `tell`.",
    )
    mailbox_subparsers = parser.add_subparsers(dest="mailbox_command", required=True)
    _add_receive_parsers(mailbox_subparsers)
    receipt = mailbox_subparsers.add_parser(
        "receipt",
        help="Say whether messages `tell` sent were received",
        description="Prints each message ID with `pending`, `delivered <time>` or `unknown`.",
    )
    receipt.add_argument("messages", nargs="+", metavar="MESSAGE_ID", help="An ID `tell` printed")
    receipt.set_defaults(func=cmd_receipt)
    service_cli.add_parser(mailbox_subparsers)
