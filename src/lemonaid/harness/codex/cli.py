"""CLI commands for Codex CLI integration."""

import argparse
import sys

from ... import untracked
from . import daemon, session_end
from .notify import dismiss_session, handle_dismiss, handle_notification, handle_turn_hook


@untracked.hook
def cmd_notify(args: argparse.Namespace) -> None:
    """Handle Codex CLI notification hook."""
    handle_notification(
        stdin_data=args.payload,
        session_id=args.session_id,
        session_path=args.session_path,
        cwd=args.cwd,
        name=args.name,
        message=args.message,
        notification_type=args.notification_type,
    )


@untracked.hook
def cmd_dismiss(args: argparse.Namespace) -> None:
    """Handle Codex CLI dismiss hook (mark notification as read)."""
    if args.session_id:
        dismiss_session(args.session_id)
    else:
        handle_dismiss()


@untracked.hook
def cmd_turn(_args: argparse.Namespace) -> None:
    handle_turn_hook()


@untracked.hook
def cmd_session_end(_args: argparse.Namespace) -> None:
    session_end.handle_session_end()


def cmd_interrupt(args: argparse.Namespace) -> None:
    try:
        held = daemon.interrupt(args.address, args.thread)
    except daemon.Unreachable as error:
        print(f"left Codex thread {args.thread} on the Codex daemon: {error}", file=sys.stderr)
        sys.exit(1)

    print(f"{'interrupted' if held else 'the Codex daemon holds no'} Codex thread {args.thread}")


def setup_parser(subparsers: argparse._SubParsersAction) -> None:
    """Set up the codex subcommand."""
    codex_parser = subparsers.add_parser(
        "codex",
        help="Codex CLI integration",
    )
    codex_subparsers = codex_parser.add_subparsers(dest="codex_command")

    notify_parser = codex_subparsers.add_parser(
        "notify",
        help="Handle notification from Codex CLI notify hook (reads JSON from stdin)",
    )
    notify_parser.add_argument(
        "payload",
        nargs="?",
        help="JSON payload from Codex notify hook (passed as a single argument)",
    )
    notify_parser.add_argument(
        "--session-id",
        "-s",
        help="Session ID to associate with the notification",
    )
    notify_parser.add_argument(
        "--session-path",
        help="Path to Codex session jsonl file",
    )
    notify_parser.add_argument(
        "--cwd",
        help="Working directory for the session",
    )
    notify_parser.add_argument(
        "--name",
        help="Display name for the session",
    )
    notify_parser.add_argument(
        "--message",
        help="Notification message override",
    )
    notify_parser.add_argument(
        "--notification-type",
        help="Notification/event type (e.g., agent-turn-complete)",
    )
    notify_parser.set_defaults(func=cmd_notify)

    dismiss_parser = codex_subparsers.add_parser(
        "dismiss",
        help="Mark session's notification as read (reads JSON from stdin)",
    )
    dismiss_parser.add_argument(
        "--session-id",
        "-s",
        help="Session ID to dismiss (if not provided, reads from stdin)",
    )
    dismiss_parser.set_defaults(func=cmd_dismiss)

    codex_subparsers.add_parser(
        "turn",
        help="Record a turn's start, tool use or interrupt from Codex's hooks (reads hook JSON)",
    ).set_defaults(func=cmd_turn)
    codex_subparsers.add_parser("tool-used", help=argparse.SUPPRESS).set_defaults(func=cmd_turn)

    codex_subparsers.add_parser(
        "session-end",
        help="Record that a session was quit (SessionEnd hook; reads JSON from stdin)",
    ).set_defaults(func=cmd_session_end)

    interrupt_parser = codex_subparsers.add_parser(
        "interrupt",
        help="Interrupt any turn a Codex thread runs on Codex's shared daemon, which then unloads it",
    )
    interrupt_parser.add_argument("thread")
    interrupt_parser.add_argument(
        "--address", default=daemon.SCHEME, help="the daemon's unix:// address"
    )
    interrupt_parser.set_defaults(func=cmd_interrupt)

    codex_parser.set_defaults(func=lambda a: codex_parser.print_help())
