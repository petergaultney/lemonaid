"""`lemonaid send-file`."""

import argparse
import sys
import typing as ty
from pathlib import Path

from .. import brief
from ..inbox import db
from ..stand import attachments
from . import log


def _fail(why: str, copies: list[attachments.Attached] = ()) -> ty.NoReturn:
    for each in copies:
        attachments.drop(each.id)

    print(why, file=sys.stderr)
    sys.exit(1)


def cmd_send_file(args: argparse.Namespace) -> None:
    with db.connect() as conn:
        try:
            channel = brief.lemon.self_channel(conn, args.channel)
        except LookupError as error:
            _fail(f"can't tell which lemon you are: {error}; pass --channel")

    kept = [attachments.keep(Path(each).expanduser()) for each in args.files]
    copies = [each for each in kept if not isinstance(each, str)]
    if refused := [each for each in kept if isinstance(each, str)]:
        _fail("\n".join(refused), copies)

    log.record(channel, args.caption, copies)
    print(f"sent {len(copies)} file{'s' if len(copies) != 1 else ''} to your user's stand page")


def setup_parser(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "send-file",
        help="Show your user files, on your page in the stand",
        description="Copies each file and shows it in your conversation on the stand: an image "
        "as a picture, any other file as a link.",
    )
    parser.add_argument("files", nargs="+", metavar="FILE")
    parser.add_argument("--caption", default="", help="A line to show with the files")
    parser.add_argument("--channel", default="", help="Your channel, overriding self detection")
    parser.set_defaults(func=cmd_send_file)
